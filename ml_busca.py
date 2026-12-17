"""
Busca automática de ofertas no Mercado Livre (API oficial) + link com o seu rastreio de afiliado.

Como o link de afiliado é montado:
  Você gera UM link no painel de afiliados (qualquer produto) e coloca no secret ML_LINK_AFILIADO.
  O robô abre esse link, lê os códigos de rastreio dele (matt_word / matt_tool)
  e coloca os mesmos códigos em cada produto que encontrar.
  ⚠️ Teste antes: veja no painel de afiliados se os cliques/vendas aparecem.

Acesso à API (o robô tenta nesta ordem):
  1. sem login (às vezes o ML libera)
  2. ML_APP_ID + ML_SECRET (app grátis em developers.mercadolivre.com.br)
  3. refresh token salvo no estado.json (gerado a partir do ML_CODE na primeira vez)
"""

import chance_venda
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.mercadolibre.com"
UA = {"User-Agent": "Mozilla/5.0 (robo-ofertas)", "Accept": "application/json"}

# Palavras de busca padrão por tópico (dá para trocar no topicos.txt, depois do "|")
BUSCA_PADRAO = {
    "placas": ["placa de video rtx", "placa de video rx"],
    "processadores": ["processador ryzen", "processador intel core"],
    "placamae": ["placa mae am4", "placa mae am5", "placa mae lga1700"],
    "memoria": ["memoria ram ddr4 gamer", "memoria ram ddr5"],
    "armazenamento": ["ssd nvme 1tb", "ssd 500gb"],
    "fontes": ["fonte 650w 80 plus", "fonte 750w 80 plus"],
    "perifericos": ["mouse gamer", "teclado mecanico gamer", "headset gamer"],
    "monitores": ["monitor gamer 144hz", "monitor gamer 165hz"],
    "consoles": ["playstation 5", "xbox series", "jogo ps5"],
    "setup": ["cadeira gamer", "gabinete gamer", "water cooler"],
    "notebooks": ["notebook gamer", "notebook"],
    "eletronicos": ["smartphone", "fone bluetooth", "smartwatch", "smart tv", "caixa de som bluetooth", "tablet"],
    "casa": ["air fryer", "aspirador robo", "panela eletrica", "jogo de panelas", "cafeteira", "organizador"],
    "moda": ["tenis masculino", "tenis feminino", "mochila", "relogio", "camiseta", "jaqueta"],
    "geral": ["kit ferramentas", "brinquedo", "perfume", "suplemento whey", "barbeador", "lampada inteligente", "pet"],
}


def _get(url, token=None):
    headers = dict(UA)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return json.load(r)


def _post_token(dados):
    corpo = urllib.parse.urlencode(dados).encode()
    req = urllib.request.Request(f"{API}/oauth/token", data=corpo, headers={
        **UA, "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def obter_token(estado):
    """Devolve um access token (ou None para tentar sem login)."""
    app, segredo = os.environ.get("ML_APP_ID"), os.environ.get("ML_SECRET")
    if not (app and segredo):
        return None
    ml = estado.setdefault("ml", {})
    if ml.get("token") and ml.get("expira", 0) > time.time() + 60:
        return ml["token"]

    tentativas = []
    if ml.get("refresh"):
        tentativas.append({"grant_type": "refresh_token", "refresh_token": ml["refresh"]})
    if os.environ.get("ML_CODE") and not ml.get("code_usado") == os.environ["ML_CODE"]:
        tentativas.append({"grant_type": "authorization_code", "code": os.environ["ML_CODE"],
                           "redirect_uri": os.environ.get("ML_REDIRECT", "https://www.google.com")})
        ml["code_usado"] = os.environ["ML_CODE"]
    tentativas.append({"grant_type": "client_credentials"})

    for dados in tentativas:
        try:
            r = _post_token({**dados, "client_id": app, "client_secret": segredo})
        except urllib.error.HTTPError as e:
            print(f"Token ML ({dados['grant_type']}) recusado: {e.code} {e.read()[:200]!r}")
            continue
        ml["token"] = r["access_token"]
        ml["expira"] = time.time() + int(r.get("expires_in", 21600))
        if r.get("refresh_token"):
            ml["refresh"] = r["refresh_token"]  # o ML troca o refresh a cada uso: guardamos o novo
        print(f"Token ML obtido ({dados['grant_type']})")
        return ml["token"]
    return None


def codigos_afiliado(estado):
    """Lê matt_word / matt_tool do seu link de afiliado (uma vez) e guarda no estado."""
    ml = estado.setdefault("ml", {})
    if ml.get("rastreio"):
        return ml["rastreio"]
    link = os.environ.get("ML_LINK_AFILIADO", "").strip()
    if not link:
        return None
    url_final = link
    if "matt_" not in link:  # link curto: segue os redirecionamentos
        req = urllib.request.Request(link, headers={"User-Agent": UA["User-Agent"]})
        with urllib.request.urlopen(req, timeout=30) as r:
            url_final = r.geturl()
            corpo = r.read(300_000).decode("utf-8", "ignore")
        if "matt_" not in url_final:  # às vezes o código vem dentro da página
            achado = re.search(r"matt_word=[^\"'&\s]+(?:&amp;|&)matt_tool=[^\"'&\s]+", corpo)
            url_final = "https://x/?" + achado.group(0).replace("&amp;", "&") if achado else url_final
    params = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url_final).query))
    rastreio = {k: v for k, v in params.items() if k in ("matt_word", "matt_tool")}
    if len(rastreio) < 2:
        print("Não consegui ler matt_word/matt_tool do ML_LINK_AFILIADO. Final:", url_final[:200])
        return None
    ml["rastreio"] = rastreio
    print("Rastreio de afiliado:", rastreio)
    return rastreio


def link_afiliado(permalink, rastreio):
    partes = urllib.parse.urlparse(permalink)
    q = dict(urllib.parse.parse_qsl(partes.query))
    q.update(rastreio)
    return urllib.parse.urlunparse(partes._replace(query=urllib.parse.urlencode(q), fragment=""))


def imagem_grande(thumb):
    return (thumb or "").replace("http://", "https://").replace("-I.jpg", "-O.jpg").replace("-I.webp", "-O.webp")


def buscar(termo, token, limite=50):
    url = f"{API}/sites/MLB/search?" + urllib.parse.urlencode({"q": termo, "limit": limite})
    try:
        return _get(url, token).get("results", [])
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and token is None:
            raise PermissionError("A API do ML pediu login: configure ML_APP_ID e ML_SECRET.")
        raise


def buscar_ofertas(estado, topicos_busca, ja_conhecidos, desconto_min=20, por_topico=3, topicos_por_rodada=3):
    """
    Procura ofertas em alguns tópicos (rodízio) e devolve linhas prontas para o ofertas.csv.
    topicos_busca: {'placas': ['placa de video rtx', ...], ...}
    """
    rastreio = codigos_afiliado(estado)
    if not rastreio:
        print("Busca automática desligada: falta ML_LINK_AFILIADO válido.")
        return []
    token = obter_token(estado)

    cats = [c for c, termos in topicos_busca.items() if termos]
    if not cats:
        return []
    inicio = estado.get("ml", {}).get("rodizio", 0) % len(cats)
    escolhidas = (cats[inicio:] + cats[:inicio])[:topicos_por_rodada]
    estado.setdefault("ml", {})["rodizio"] = inicio + topicos_por_rodada

    novas = []
    for cat in escolhidas:
        candidatos = []
        for termo in random.sample(topicos_busca[cat], min(2, len(topicos_busca[cat]))):
            try:
                resultados = buscar(termo, token)
            except PermissionError as e:
                print(e)
                return novas
            except Exception as e:
                print(f"Busca '{termo}' falhou: {e}")
                continue
            for it in resultados:
                preco, original = it.get("price"), it.get("original_price")
                if not preco or not original or original <= preco:
                    continue
                desconto = (1 - preco / original) * 100
                if desconto < desconto_min or it.get("condition") != "new":
                    continue
                if it["id"] in ja_conhecidos:
                    continue
                candidatos.append((desconto, it))
        candidatos.sort(key=lambda x: -x[0])
        pegos = 0
        for desconto, it in candidatos:
            if it["id"] in ja_conhecidos:
                continue
            ja_conhecidos.add(it["id"])
            novas.append({
                "categoria": cat,
                "titulo": it["title"][:120],
                "preco_de": f"{it['original_price']:.2f}",
                "preco_por": f"{it['price']:.2f}",
                "cupom": "",
                "link_afiliado": link_afiliado(it["permalink"], rastreio),
                "imagem_url": imagem_grande(it.get("thumbnail")),
                "enviado_em": "",
                "ml_id": it["id"],
            })
            pegos += 1
            if pegos >= por_topico:
                break
        print(f"[busca {cat}] {pegos} ofertas novas (de {len(candidatos)} com desconto)")
    return novas


# ---------------------------------------------------------------------------
# Busca pela "vitrine de afiliado": a busca da API do ML é bloqueada para apps (403),
# mas a página que abre quando alguém clica num link meli.la mostra ~30 produtos
# parecidos, com preço antigo, preço atual e desconto. O robô usa os links que você
# já mandou como "sementes" e garimpa as ofertas boas dessas vitrines.
# ---------------------------------------------------------------------------
def _cartoes(pagina):
    """Extrai os produtos da vitrine: id, título, url, foto, preço de/por e desconto."""
    produtos = []
    for bloco in pagina.split('"unique_id":"')[1:]:
        bloco = bloco[:6000]
        m_id = re.search(r'"metadata":\{"id":"(MLB\d+)"', bloco)
        m_url = re.search(r'"url":"(www\.mercadoli[^"]+)"', bloco)
        m_tit = re.search(r'"type":"title","id":"title","title":\{"text":"([^"]+)"', bloco)
        m_foto = re.search(r'"pictures":\[\{"id":"([^"]+)"', bloco)
        m_preco = re.search(r'"previous_price":\{"value":([\d.]+)[^{}]*\},"current_price":\{"value":([\d.]+)', bloco)
        if not (m_id and m_url and m_tit and m_preco):
            continue
        url = "https://" + m_url.group(1).replace("\\u002F", "/").replace("\\/", "/")
        try:
            titulo = json.loads('"' + m_tit.group(1) + '"')
        except ValueError:
            titulo = m_tit.group(1)
        de, por = float(m_preco.group(1)), float(m_preco.group(2))
        produtos.append({
            "ml_id": m_id.group(1), "titulo": titulo[:120], "permalink": url, "preco_de": de, "preco_por": por,
            "imagem_url": f"https://http2.mlstatic.com/D_NQ_NP_{m_foto.group(1)}-O.jpg" if m_foto else "",
            "desconto": round((1 - por / de) * 100) if de > por > 0 else 0})
    return produtos


def buscar_por_vitrine(estado, ofertas, ja_conhecidos, desconto_min=25, maximo=6, sementes_por_rodada=2):
    rastreio = codigos_afiliado(estado) or {"matt_word": "samuel10santos06", "matt_tool": "96833758"}
    tech_semente = re.compile(r"(placa|rtx|ryzen|intel|processador|ssd|mem[óo]ria|fonte|teclado|mouse|headset|"
                              r"monitor|gabinete|cadeira gamer|notebook|console|controle|webcam|cooler|pc )", re.I)
    candidatas = []
    for pos, o in enumerate(ofertas):
        link = (o.get("link_afiliado") or "").strip()
        if re.search(r"https?://(meli\.la|mercadolivre\.com/sec)/", link):
            candidatas.append((bool(tech_semente.search(o.get("titulo") or "")), pos, link))
    candidatas.sort(reverse=True)  # links de computador primeiro, depois os mais recentes
    sementes = []
    for _, _, link in candidatas:
        if link not in sementes:
            sementes.append(link)
    if not sementes:
        print("[vitrine] sem links do ML para usar de semente")
        return []
    sementes = sementes[:40]
    ml = estado.setdefault("ml", {})
    inicio = ml.get("vitrine_idx", 0) % len(sementes)
    escolhidas = [sementes[(inicio + i) % len(sementes)] for i in range(min(sementes_por_rodada, len(sementes)))]
    ml["vitrine_idx"] = inicio + len(escolhidas)
    achados, vistos_agora = [], set()
    for semente in escolhidas:
        try:
            req = urllib.request.Request(semente, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                              "Chrome/131.0 Safari/537.36", "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=30) as r:
                pagina = r.read(6_000_000).decode("utf-8", "ignore")
        except Exception as e:
            print("[vitrine] falhou:", semente, e)
            continue
        cartoes = _cartoes(pagina)
        titulos = {(o.get("titulo") or "").strip().lower()[:60] for o in ofertas}
        bons = [c for c in cartoes if c["desconto"] >= chance_venda.desconto_minimo(c["titulo"], desconto_min)
                and c["ml_id"] not in ja_conhecidos
                and c["titulo"].strip().lower()[:60] not in titulos
                and c["ml_id"] not in vistos_agora and not re.search(r"gift ?card|cart[ãa]o presente", c["titulo"], re.I)]
        print(f"[vitrine] {semente} → {len(cartoes)} produtos, {len(bons)} com {desconto_min}%+ de desconto e novos")
        for c in bons:
            vistos_agora.add(c["ml_id"])
            achados.append(c)
    # computador/gamer primeiro; e no máximo 1 produto do mesmo tipo por rodada (nada de 7 parafusadeiras)
    tech = re.compile(r"(placa|rtx|gtx|radeon|ryzen|intel|processador|ssd|nvme|mem[óo]ria|ddr|fonte|teclado|mouse|"
                      r"headset|monitor|gabinete|cadeira gamer|notebook|console|playstation|xbox|nintendo|controle|"
                      r"webcam|microfone|roteador|hd externo|pendrive|cooler|water ?cooler|mousepad|placa-m[ãa]e)", re.I)
    # ordena pela chance de venda (desconto, preço, tipo); tech continua com vantagem, casa/TV entram se a promo for boa
    achados.sort(key=lambda c: chance_venda.nota(c["titulo"], c["preco_por"], c["desconto"]), reverse=True)
    for c in achados[:8]:
        print(f"[nota] {chance_venda.nota(c['titulo'], c['preco_por'], c['desconto']):5} {c['desconto']}% {c['titulo'][:50]}")
    escolhidos, tipos = [], set()
    for c in achados:
        tipo = c["titulo"].lower().split()[0]
        if tipo in tipos:
            continue
        tipos.add(tipo)
        escolhidos.append(c)
        if len(escolhidos) >= maximo:
            break
    novas = []
    for c in escolhidos:
        novas.append({
            "categoria": "", "titulo": c["titulo"], "preco_de": f"{c['preco_de']:.2f}".replace(".", ","),
            "preco_por": f"{c['preco_por']:.2f}".replace(".", ","), "cupom": "",
            "link_afiliado": link_afiliado(c["permalink"], rastreio), "imagem_url": c["imagem_url"],
            "enviado_em": "", "ml_id": c["ml_id"]})
    return novas
