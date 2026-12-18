"""
Robô de ofertas do Mercado Livre para UM grupo do Telegram com TÓPICOS.

Cada categoria é um tópico; ofertas no grupo são silenciosas.
Alertas privados são opt-in por categoria ou modelo de produto.

  - topicos.txt  : lista de categorias e o nome de cada tópico
  - ofertas.csv  : as ofertas; a coluna categoria diz o tópico
                   (vazia = o robô tenta adivinhar pelo título: "RTX 4060" -> placas)
  - estado.json  : criado pelo robô (id do grupo e dos tópicos). Não precisa mexer.

Na primeira vez o robô descobre o grupo sozinho e CRIA os tópicos que faltarem.

Uso:
  python bot.py            -> uma rodada (ideal para GitHub Actions)
  python bot.py --teste    -> mostra prévias, não envia nada
  python bot.py --loop 30  -> fica ligado, uma rodada a cada 30 min

Configuração (Secrets do GitHub ou .env):
  TELEGRAM_TOKEN   token do @BotFather
  TELEGRAM_GRUPO   (opcional) id do grupo, ex: -1001234567890. Se vazio, o robô descobre.
  POR_RODADA       quantas ofertas postar por rodada (padrão 2)
  HORARIO_INICIO / HORARIO_FIM   janela de postagem (padrão 0 e 24: o dia todo)
"""

import csv
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_OFERTAS = os.path.join(PASTA, "ofertas.csv")
ARQ_TOPICOS = os.path.join(PASTA, "topicos.txt")
ARQ_ESTADO = os.path.join(PASTA, "estado.json")
COLUNAS = ["categoria", "titulo", "preco_de", "preco_por", "cupom",
           "link_afiliado", "imagem_url", "enviado_em", "ml_id"]
FUSO = timezone(timedelta(hours=-3))

# Palavras que ajudam a adivinhar a categoria pelo título (quando a coluna categoria está vazia)
PALAVRAS = {
    "placas": r"\b(rtx|gtx|rx ?\d{3,4}|radeon|geforce|placa de v[ií]deo|arc a\d)",
    "processadores": r"\b(ryzen|core i[3579]|core ultra|processador|intel core|athlon)",
    "placamae": r"\b(placa[- ]m[aã]e|b450|b550|b650|a520|x570|b760|h610|z790|lga ?1700|am5\b|am4\b)",
    "memoria": r"\b(mem[oó]ria ram|ddr4|ddr5|\d+ ?gb ram)",
    "armazenamento": r"\b(ssd|nvme|hd externo|hd interno|m\.2)",
    "fontes": r"(^fonte\b(?!.*(carregador|celular|notebook))|\bfonte (atx|gamer|modular|\d+ ?w)|80 ?(plus|\+)|\bpsu\b)",
    "perifericos": r"\b(mouse|teclado|headset|mousepad|microfone|webcam|controle)",
    "monitores": r"\b(monitor|\d{3} ?hz)",
    "consoles": r"\b(playstation|ps5|ps4|xbox|nintendo|switch|jogo .*(ps5|xbox|switch))",
    "setup": r"\b(cadeira gamer|mesa gamer|gabinete|cooler|water ?cooler|ventoinha|fan rgb)",
    "notebooks": r"\b(notebook|laptop)",
    "eletronicos": r"\b(smartphone|celular|iphone|galaxy|redmi|fone|smartwatch|smart ?tv|tablet|caixa de som|alexa|echo dot)",
    "casa": r"\b(air ?fryer|fritadeira|panela|cafeteira|aspirador|liquidificador|micro-?ondas|organizador|cozinha|geladeira|ventilador)",
    "moda": r"\b(t[eê]nis|camiseta|camisa|jaqueta|cal[cç]a|bermuda|vestido|mochila|rel[oó]gio|bolsa|bon[eé])",
}


def chave(t):
    t = unicodedata.normalize("NFKD", (t or "").strip().lower())
    return "".join(c for c in t if not unicodedata.combining(c)).replace(" ", "").replace("-", "")


def carregar_env():
    caminho = os.path.join(PASTA, ".env")
    if os.path.exists(caminho):
        for linha in open(caminho, encoding="utf-8"):
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                k, v = linha.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def ler_topicos(com_busca=False):
    """
    topicos.txt -> {'placas': 'Placas de Vídeo', ...} na ordem do arquivo.
    Com com_busca=True devolve também {'placas': ['termo1', 'termo2'], ...} (o que vem depois do "|").
    """
    import ml_busca
    topicos, buscas = {}, {}
    if os.path.exists(ARQ_TOPICOS):
        for linha in open(ARQ_TOPICOS, encoding="utf-8"):
            linha = linha.split("#", 1)[0].strip()
            if "=" in linha:
                cat, resto = linha.split("=", 1)
                nome, _, termos = resto.partition("|")
                if nome.strip():
                    c = chave(cat)
                    topicos[c] = nome.strip()
                    lista = [t.strip() for t in termos.split(",") if t.strip()]
                    buscas[c] = lista or ml_busca.BUSCA_PADRAO.get(c, [])
    return (topicos, buscas) if com_busca else topicos


def ler_estado():
    import cofre
    if os.path.exists(ARQ_ESTADO):
        return cofre.abrir(json.load(open(ARQ_ESTADO, encoding="utf-8")))
    return {"grupo": None, "topicos": {}}


def salvar_estado(e):
    import cofre  # tokens (ML, TikTok) vão cifrados: o repositório pode ficar público sem vazar nada
    json.dump(cofre.fechar(e), open(ARQ_ESTADO, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def ler_ofertas():
    if not os.path.exists(ARQ_OFERTAS):
        return []
    with open(ARQ_OFERTAS, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def salvar_ofertas(ofertas):
    with open(ARQ_OFERTAS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS, extrasaction="ignore")
        w.writeheader()
        for o in ofertas:
            w.writerow({c: o.get(c, "") for c in COLUNAS})


def categoria_de(o, topicos):
    cat = chave(o.get("categoria"))
    if cat:
        return cat
    titulo = (o.get("titulo") or "").lower()
    # o tipo do produto quase sempre está nas primeiras palavras ("Notebook ... Ryzen 5", "SSD ... para PC Notebook")
    inicio = " ".join(titulo.split()[:2])
    if "notebooks" in topicos and re.match(r"(notebook|laptop|chromebook|macbook|ultrabook)", inicio):
        return "notebooks"
    for c, padrao in PALAVRAS.items():
        if c in topicos and re.search(padrao, inicio):
            return c
    # eletrodomésticos vão pra casa (senão "controle", "LED" etc. jogam em periféricos/eletrônicos)
    if "casa" in topicos and re.search(r"(fog[ãa]o|cooktop|fogareiro|aspirador|air ?fryer|panela|liquidificador|"
                                       r"cafeteira|micro-?ondas|geladeira|ventilador|ferro de passar|batedeira|sanduicheira|bab[áa] eletr)", titulo):
        return "casa"
    # computador completo vai pra setup (senão cai em SSD/memória por causa da ficha técnica)
    if "setup" in topicos and re.search(r"\b(pc|computador|cpu gamer|kit gamer|desktop)\b", titulo) \
            and not re.search(r"\bnotebook\b", titulo):
        return "setup"
    for c, padrao in PALAVRAS.items():
        if c in topicos and re.search(padrao, titulo):
            return c
    return "geral" if "geral" in topicos else ""


def numero(v):
    if not v:
        return None
    v = str(v).replace("R$", "").strip()
    if "," in v:
        v = v.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", v):  # "1.198" = mil cento e noventa e oito
        v = v.replace(".", "")
    try:
        return float(v)
    except ValueError:
        return None


def reais(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def montar_mensagem(o):
    titulo = html.escape((o.get("titulo") or "").strip())
    de, por = numero(o.get("preco_de")), numero(o.get("preco_por"))
    linhas = [f"🔥 <b>{titulo}</b>", ""]
    if de and por and de > por:
        linhas.append(f"❌ De: <s>{reais(de)}</s>")
        linhas.append(f"✅ <b>Por: {reais(por)}</b>  (-{round((1 - por / de) * 100)}%)")
    elif por:
        linhas.append(f"✅ <b>Por: {reais(por)}</b>")
    cupom = (o.get("cupom") or "").strip()
    if cupom:
        linhas.append(f"🎟️ Cupom: <code>{html.escape(cupom)}</code>")
    loja = loja_de(o.get("link_afiliado")) or ("ml", "Mercado Livre", "🟡")
    linhas += ["", f"{loja[2]} {loja[1]}", f"👉 {html.escape(o['link_afiliado'].strip())}",
               "", "<i>Link de afiliado · preço pode mudar a qualquer momento</i>"]
    return "\n".join(linhas)


def tg(metodo, dados=None):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/{metodo}"
    limpos = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
              for k, v in (dados or {}).items() if v is not None}
    corpo = urllib.parse.urlencode(limpos).encode()
    with urllib.request.urlopen(url, data=corpo, timeout=30) as r:
        resp = json.load(r)
    if not resp.get("ok"):
        raise RuntimeError(resp)
    return resp["result"]


RE_LINK = re.compile(r"https?://\S+")

# lojas aceitas (o dono pediu: Mercado Livre, Shopee, Amazon e KaBuM!)
LOJAS = [
    ("shopee", "Shopee", "🟠", r"(^|\.)(shopee\.com\.br|shope\.ee)$"),
    ("amazon", "Amazon", "📦", r"(^|\.)(amazon\.com\.br|amzn\.to|a\.co|amzn\.com|link\.amazon)$"),
    ("kabum", "KaBuM!", "🔶", r"(^|\.)(kabum\.com\.br|tidd\.ly|awin1\.com)$"),
    ("ml", "Mercado Livre", "🟡", r"(^|\.)(meli\.la|mercadolivre\.com(\.br)?|mercadolibre\.com|mlstatic\.com)$"),
]


AMAZON_TAG = os.environ.get("AMAZON_TAG", "rattechpromos-20")


def link_amazon_com_tag(link):
    """Qualquer link da Amazon (até o do app, sem ser de afiliado) vira link de afiliado com a sua tag."""
    try:
        if re.match(r"https?://(amzn\.to|a\.co|amzn\.com|link\.amazon)/", link):  # link curto: descobre o endereço completo
            req = urllib.request.Request(link, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:  # GET: segue todos os redirecionamentos
                    link = r.geturl()
            except urllib.error.HTTPError as e:  # a Amazon às vezes responde erro, mas o endereço final vem junto
                link = e.geturl() or link
        partes = urllib.parse.urlsplit(link)
        if not partes.netloc.endswith("amazon.com.br"):
            return link
        m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", partes.path)
        if m:  # link limpo: amazon.com.br/dp/ASIN?tag=...
            return f"https://www.amazon.com.br/dp/{m.group(1)}?tag={AMAZON_TAG}"
        q = dict(urllib.parse.parse_qsl(partes.query))
        q["tag"] = AMAZON_TAG
        return urllib.parse.urlunsplit(partes._replace(query=urllib.parse.urlencode(q), fragment=""))
    except Exception as e:
        print("Não consegui ajustar o link da Amazon:", e)
        return link


def loja_de(link):
    """Devolve (código, nome, emoji) da loja do link, ou None se não for uma loja aceita."""
    m = re.match(r"https?://([^/?#]+)", (link or "").strip().lower())
    host = m.group(1) if m else ""
    for cod, nome, emoji, padrao in LOJAS:
        if re.search(padrao, host):
            return cod, nome, emoji
    return None
RE_PRECO = r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)"


def ler_pagina_produto(link):
    """
    Abre o link do Mercado Livre e lê nome, foto e preços da própria página
    (as mesmas informações que aparecem na prévia do link). Devolve {} se não conseguir.
    """
    import html as _html
    req = urllib.request.Request(link, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept-Language": "pt-BR,pt;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            pagina = r.read(2_000_000).decode("utf-8", "ignore")
    except Exception as e:
        print("Não consegui abrir o link para ler os dados:", e)
        return {}

    def meta(prop):
        m = (re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(prop), pagina)
             or re.search(r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % re.escape(prop), pagina))
        return _html.unescape(m.group(1)).strip() if m else ""

    dados = {}
    titulo = meta("og:title")
    titulo = re.sub(r"\s*[|-]\s*(Mercado Livre|Amazon\.com\.br|Amazon|KaBuM!?|Shopee Brasil|Shopee).*$", "", titulo,
                    flags=re.I).strip()
    titulo = re.sub(r"^(Amazon\.com\.br\s*:\s*)", "", titulo).strip()
    preco_no_titulo = re.search(r"\s*-\s*R\$\s*([\d.]+(?:,\d{1,2})?)\s*$", titulo)
    if preco_no_titulo:  # ex: "Processador Ryzen 7 5700 - R$ 929,69"
        dados["preco_por"] = preco_no_titulo.group(1)
        titulo = titulo[:preco_no_titulo.start()].strip()
    if titulo:
        dados["titulo"] = titulo[:120]
    imagem = meta("og:image")
    imagem = re.sub(r"-[A-Z]\.(webp|jpg)$", r"-O.jpg", imagem)  # versão grande em JPG
    if imagem:
        dados["imagem_url"] = imagem
    preco = meta("product:price:amount") or meta("og:price:amount")
    if not preco:
        m = re.search(r'"price"\s*:\s*"?(\d+(?:\.\d+)?)', pagina)
        preco = m.group(1) if m else ""
    # O ML guarda o par "preço anterior / preço atual" de cada produto da página.
    # Pega o par cujo preço atual bate com o preço do link (ou o primeiro, que é o produto compartilhado).
    pares = re.findall(r'"previous_price"\s*:\s*\{\s*"value"\s*:\s*([\d.]+)[^{}]*\}\s*,\s*'
                       r'"current_price"\s*:\s*\{\s*"value"\s*:\s*([\d.]+)', pagina)
    atual = numero(dados.get("preco_por") or preco)
    par = next((p for p in pares if atual and abs(float(p[1]) - atual) < 0.01), pares[0] if pares else None)
    if par:
        dados.setdefault("preco_por", par[1])
        if float(par[0]) > float(par[1]):
            dados["preco_de"] = par[0]
    m_orig = None if par else re.search(r'"original_price"\s*:\s*"?(\d+(?:\.\d+)?)', pagina)
    if preco and "preco_por" not in dados:
        dados["preco_por"] = preco
    if m_orig and dados.get("preco_por") and float(m_orig.group(1)) > (numero(dados["preco_por"]) or 0):
        dados["preco_de"] = m_orig.group(1)
    return dados


def ler_mensagem_oferta(texto):
    """
    Transforma a mensagem que você manda para o robô numa oferta. Exemplo:
        RTX 4060 8GB Galax
        de 2399,90 por 1899,90
        cupom GAMER10
        https://mercadolivre.com/sec/abc123
    Só o título (1ª linha) e o link são obrigatórios. Pode escrever "categoria placas" numa linha.
    """
    link = RE_LINK.search(texto or "")
    if not link:
        return None
    o = {c: "" for c in COLUNAS}
    o["link_afiliado"] = link.group(0)
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    sem_link = [l for l in linhas if not RE_LINK.search(l)]
    if sem_link:  # a 1ª linha é sempre o título (ex: "Kit de 2 controles" não vira preço)
        o["titulo"] = sem_link.pop(0)
    for l in sem_link:
        b = l.lower()
        m_de = re.search(r"\bde:?\s*(?:r\$\s*)?" + RE_PRECO, b)
        m_por = re.search(r"\bpor:?\s*(?:r\$\s*)?" + RE_PRECO, b)
        if m_de or m_por:
            o["preco_de"] = m_de.group(1) if m_de else ""
            o["preco_por"] = m_por.group(1) if m_por else ""
        elif b.startswith("cupom"):
            o["cupom"] = l.split(None, 1)[1] if " " in l else ""
        elif b.startswith("categoria"):
            o["categoria"] = l.split(None, 1)[1] if " " in l else ""
        elif not o["titulo"]:
            o["titulo"] = l
    if not o["titulo"]:
        o["titulo"] = "Oferta " + (loja_de(o["link_afiliado"]) or ("", "Mercado Livre"))[1]
    return o


def ler_atualizacoes(estado, ofertas, topicos):
    """
    Lê o que chegou para o robô desde a última vez:
      - descobre o grupo (quando o robô é adicionado ou alguém fala lá)
      - transforma as mensagens que VOCÊ manda no privado do robô em ofertas na fila
    """
    params = {"allowed_updates": '["my_chat_member","message","callback_query"]', "timeout": 0}
    if estado.get("ultimo_update"):
        params["offset"] = estado["ultimo_update"] + 1
    novas = 0
    ajuda_enviada = False
    eu = tg("getMe")
    atualizacoes = tg("getUpdates", params)
    print(f"Robô conectado: @{eu.get('username')} | {len(atualizacoes)} atualizações novas no Telegram")
    import assinantes
    for upd in atualizacoes:
        estado["ultimo_update"] = upd["update_id"]
        if upd.get("callback_query"):
            assinantes.callback(upd["callback_query"], estado, topicos)
            continue
        for k in ("my_chat_member", "message"):
            chat = (upd.get(k) or {}).get("chat") or {}
            if chat.get("type") == "supergroup" and not estado.get("grupo"):
                estado["grupo"] = chat["id"]
                print(f"Grupo encontrado: {chat.get('title')} ({chat['id']})")
                if estado.get("dono"):
                    tg("sendMessage", {"chat_id": estado["dono"], "text":
                       f"✅ Grupo conectado: {chat.get('title')}. Vou criar os tópicos e começar a postar."})
            elif chat.get("type") == "group":
                print(f"O grupo '{chat.get('title')}' está sem Tópicos ligados: ligue Tópicos nas configurações dele.")
        msg = upd.get("message") or {}
        if (msg.get("chat") or {}).get("type") != "private":
            continue
        remetente = (msg.get("from") or {}).get("id")
        dono = int(os.environ.get("TELEGRAM_DONO") or 0) or estado.get("dono")
        if not dono:  # nunca promover um assinante a administrador automaticamente
            print("Configure TELEGRAM_DONO para os comandos administrativos.")
        if not dono or remetente != dono:  # participante do grupo: menu de alertas no privado
            assinantes.mensagem(msg, estado, topicos)
            continue
        texto = msg.get("text") or msg.get("caption") or ""
        if texto.strip().lower().startswith("/tiktok") or "state=rattech" in texto:  # conectar a conta do TikTok
            import tiktok_api
            tg("sendMessage", {"chat_id": dono, "text": tiktok_api.comando_telegram(texto, estado)[:4000]})
            continue
        if assinantes.comando_alertas(texto) or texto.strip().lower() == "alertas":  # o dono também pode testar
            assinantes.mensagem(msg, estado, topicos)
            continue
        links = RE_LINK.findall(texto)
        sem_links = [l for l in texto.splitlines() if l.strip() and not RE_LINK.search(l)]
        forcar = "postar" in texto.lower()
        # vários links de uma vez (sem nome/preço escrito) = uma oferta por link
        if len(links) > 1 and all(l.strip().lower() in ("postar",) for l in sem_links):
            pedacos = links
        else:
            pedacos = [texto]
        resposta = []
        for pedaco in pedacos:
            o = ler_mensagem_oferta(pedaco)
            if not o:
                continue
            if not loja_de(o["link_afiliado"]):
                resposta.append(f"🚫 Link de loja que eu não posto (só Mercado Livre, Shopee, Amazon e KaBuM!): "
                                f"{o['link_afiliado'][:60]}")
                continue
            if loja_de(o["link_afiliado"])[0] == "amazon":
                o["link_afiliado"] = link_amazon_com_tag(o["link_afiliado"])
            padrao = o["titulo"].startswith("Oferta ") and o["titulo"][7:] in [l[1] for l in LOJAS]
            if msg.get("photo") and len(pedacos) == 1:  # foto mandada junto vira a imagem do post
                o["imagem_url"] = msg["photo"][-1]["file_id"]
                # print da tela sem nome/preço escrito: lê o print (OCR)
                if o["titulo"].startswith("Oferta ") or not o["preco_por"]:
                    try:
                        import leitor_print
                        for k, v in leitor_print.ler(o["imagem_url"]).items():
                            if not o.get(k) or (k == "titulo" and o["titulo"].startswith("Oferta ")):
                                o[k] = v
                        o["do_print"] = "1"
                    except Exception as e:
                        print("Leitura do print falhou:", e)
            # só o link? o robô completa nome, preço e foto lendo a página do produto
            if padrao or not o["preco_por"] or not o["imagem_url"]:
                for k, v in ler_pagina_produto(o["link_afiliado"]).items():
                    if not o.get(k) or (k == "titulo" and padrao):
                        o[k] = v
                padrao = padrao and o["titulo"].startswith("Oferta ")
            if not o["preco_por"] or padrao:
                loja = loja_de(o["link_afiliado"])[1]
                resposta.append(f"✍️ Não consegui ler o nome/preço na {loja}. Mande assim:\n"
                                f"Nome do produto\npor R$ 89\n{o['link_afiliado'][:80]}\n\n(o \"de R$ ...\" é opcional, mas mostra o desconto)")
                continue
            if any(x["link_afiliado"] == o["link_afiliado"] for x in ofertas):
                resposta.append(f"🔁 Já estava na fila: {o['titulo'][:60]}")
                continue
            # filtro de qualidade: só entram ofertas com desconto bom (ou se você escrever "postar")
            de, por = numero(o.get("preco_de")), numero(o.get("preco_por"))
            desc = round((1 - por / de) * 100) if de and por and de > por else 0
            minimo = int(os.environ.get("DESCONTO_MINIMO_MANUAL", 15))
            # nas outras lojas o preço "de" vem de você; sem ele, confia na sua escolha
            sem_de_fora_do_ml = not de and loja_de(o["link_afiliado"])[0] != "ml"
            if desc < minimo and not forcar and not sem_de_fora_do_ml:
                resposta.append(f"⏭️ Pulei ({desc}% de desconto, fraco): {o['titulo'][:60]}")
                continue
            ofertas.append(o)
            novas += 1
            cat = categoria_de(o, topicos)
            extra = ""
            if o.pop("do_print", None):
                extra = (f"\n   (li do print: {o['titulo'][:50]} | de {o.get('preco_de') or '-'} por {o['preco_por']}. "
                         "Se algo saiu errado, mande de novo com nome e preço escritos.)")
            resposta.append(f"✅ Na fila ({desc}% off) → {topicos.get(cat, 'sem tópico')}: {o['titulo'][:60]}{extra}")
        if not resposta:  # /start, "oi" etc.: responde a ajuda uma vez só por rodada
            if not ajuda_enviada:
                tg("sendMessage", {"chat_id": dono, "text":
                   "👋 Robô ligado! Mande os LINKS de afiliado (Mercado Livre, Shopee, Amazon ou KaBuM!) (pode ser vários numa mensagem, "
                   "um por linha). Eu leio nome, preço e foto e só coloco na fila as promoções com desconto bom.\n\n"
                   "Quer postar uma oferta mesmo com desconto pequeno? Escreva postar junto com o link."})
                ajuda_enviada = True
            continue
        if any(r.startswith("⏭️") for r in resposta):
            resposta.append("\nPara postar uma das puladas mesmo assim, mande o link de novo com a palavra postar.")
        tg("sendMessage", {"chat_id": dono, "text": "\n".join(resposta)[:4000]})
    if novas:
        print(f"{novas} ofertas novas recebidas pelo privado")
    return novas


def preparar(estado, topicos):
    """Garante que sabemos o id do grupo e que todos os tópicos existem."""
    if os.environ.get("TELEGRAM_GRUPO"):
        estado["grupo"] = int(os.environ["TELEGRAM_GRUPO"])
    if not estado.get("grupo"):
        print("Ainda não achei o grupo: mande /ativar dentro do grupo. As ofertas ficam na fila.")
        if estado.get("dono") and not estado.get("avisou_grupo"):
            tg("sendMessage", {"chat_id": estado["dono"], "text":
               "⚠️ Ainda não sei qual é o seu grupo.\n\n1) Deixe o robô como administrador do grupo "
               "(com 'Gerenciar tópicos' ligado)\n2) Mande /ativar dentro do grupo\n\n"
               "Suas ofertas continuam guardadas na fila."})
            estado["avisou_grupo"] = True
            salvar_estado(estado)
        return False
    for cat, nome in topicos.items():
        if cat not in estado["topicos"]:
            t = tg("createForumTopic", {"chat_id": estado["grupo"], "name": nome[:128]})
            estado["topicos"][cat] = t["message_thread_id"]
            print(f"Tópico criado: {nome}")
    salvar_estado(estado)
    return True


def tg_foto(dados, jpg):
    import uuid
    lim = "----r" + uuid.uuid4().hex
    corpo = b"".join(f"--{lim}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                     for k, v in dados.items() if v is not None)
    corpo += f"--{lim}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"oferta.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode()
    corpo += jpg + f"\r\n--{lim}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendPhoto", data=corpo,
                                 headers={"Content-Type": f"multipart/form-data; boundary={lim}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        resp = json.load(r)
    if not resp.get("ok"):
        raise RuntimeError(resp)
    return resp["result"]


def enviar(o, grupo, topico, *, silencioso=None):
    texto = montar_mensagem(o)
    if silencioso is None:
        silencioso = topico is not None or str(grupo).startswith("-")
    base = {"chat_id": grupo, "message_thread_id": topico, "parse_mode": "HTML",
            "disable_notification": "true" if silencioso else "false"}
    foto = (o.get("imagem_url") or "").strip()
    if foto and os.environ.get("FOTO_REAL", "1") == "1":
        try:
            import foto_real
            foto = foto_real.melhor_foto(o) or foto
        except Exception as e:
            print("Não achei foto com cenário:", e)
    if foto and len(texto) <= 1024:
        try:
            return tg("sendPhoto", {**base, "photo": foto, "caption": texto})
        except Exception as e:
            print("Foto falhou, enviando só texto:", e)
    return tg("sendMessage", {**base, "text": texto})


def dentro_do_horario():
    h = datetime.now(FUSO).hour
    return int(os.environ.get("HORARIO_INICIO", 0)) <= h < int(os.environ.get("HORARIO_FIM", 24))


def escolher(ofertas, topicos, quantidade):
    """Pega até N ofertas pendentes, no máximo 1 por tópico, para variar."""
    escolhidas, usados = [], set()
    for o in ofertas:
        if (o.get("enviado_em") or "").strip() or not (o.get("link_afiliado") or "").strip():
            continue
        cat = categoria_de(o, topicos)
        if cat in topicos and cat not in usados:
            escolhidas.append((o, cat))
            usados.add(cat)
            if len(escolhidas) >= quantidade:
                break
    if len(escolhidas) < quantidade:  # se a fila só tiver um tópico, completa com ele mesmo
        for o in ofertas:
            if len(escolhidas) >= quantidade:
                break
            if (o.get("enviado_em") or "").strip() or not (o.get("link_afiliado") or "").strip():
                continue
            if any(o is e for e, _ in escolhidas):
                continue
            cat = categoria_de(o, topicos)
            if cat in topicos:
                escolhidas.append((o, cat))
    return escolhidas


def busca_automatica(estado, ofertas, buscas):
    """Se a fila estiver curta, procura ofertas novas no Mercado Livre sozinho."""
    if os.environ.get("BUSCA_AUTOMATICA", "1") == "0":
        return
    import ml_busca
    pendentes = sum(1 for o in ofertas if not (o.get("enviado_em") or "").strip())
    if pendentes >= por_rodada() * 3:
        return
    # não repete o mesmo produto por 7 dias
    agora = time.time()
    vistos = {k: v for k, v in estado.get("vistos", {}).items() if agora - v < 7 * 86400}
    conhecidos = set(vistos) | {o.get("ml_id") for o in ofertas if o.get("ml_id")}
    novas = []
    try:
        if os.environ.get("BUSCA_ML", "1") == "0":  # bot do Mercado Livre desligado
            pass
        elif os.environ.get("ML_BUSCA_API", "0") == "1":  # a busca da API do ML responde 403 para apps; desligada
            novas = ml_busca.buscar_ofertas(
                estado, buscas, conhecidos,
                desconto_min=int(os.environ.get("DESCONTO_MINIMO", 20)),
                por_topico=int(os.environ.get("OFERTAS_POR_TOPICO", 3)),
                topicos_por_rodada=int(os.environ.get("TOPICOS_POR_BUSCA", 3)))
    except Exception as e:
        print("Busca automática falhou:", e)
        novas = []
    if not novas and os.environ.get("BUSCA_ML", "1") != "0":  # a busca da API está bloqueada: garimpa nas vitrines
        try:
            novas = ml_busca.buscar_por_vitrine(
                estado, ofertas, conhecidos, desconto_min=int(os.environ.get("DESCONTO_MINIMO_VITRINE", 20)),
                maximo=int(os.environ.get("OFERTAS_POR_BUSCA", 6)))
        except Exception as e:
            print("Busca na vitrine falhou:", e)
            novas = []
    try:  # Shopee pela API oficial de afiliados (só roda se os secrets existirem)
        import shopee_api
        if shopee_api.configurada() and os.environ.get("BUSCA_SHOPEE", "1") != "0":
            novas += shopee_api.buscar(estado, ofertas + novas, conhecidos,
                                       desconto_min=int(os.environ.get("DESCONTO_MINIMO_SHOPEE", 20)),
                                       maximo=int(os.environ.get("OFERTAS_SHOPEE_POR_BUSCA", 4)))
    except Exception as e:
        print("Busca na Shopee falhou:", e)
    for o in novas:
        vistos[o["ml_id"]] = agora
    estado["vistos"] = vistos
    if novas:
        ofertas.extend(novas)
        del ofertas[:-500]  # mantém a planilha com no máximo 500 linhas
        salvar_ofertas(ofertas)
    salvar_estado(estado)


def por_rodada():
    """Quantas ofertas por rodada. O postar.yml manda 1, mas o dono pediu 3 a cada 15 min = 6 a cada 30 min (17/12); POR_RODADA_MIN muda isso."""
    return max(int(os.environ.get("POR_RODADA", 2)), int(os.environ.get("POR_RODADA_MIN", 6)))


def rodada(teste=False):
    topicos, buscas = ler_topicos(com_busca=True)
    if not topicos:
        sys.exit("topicos.txt está vazio.")
    ofertas = ler_ofertas()
    estado = ler_estado()
    if not teste:
        if ler_atualizacoes(estado, ofertas, topicos):
            salvar_ofertas(ofertas)
        import assinantes
        pendentes = assinantes.processar_pendentes(estado)
        if pendentes:
            print(f"Alertas adiados entregues: {pendentes}")
        salvar_estado(estado)
        busca_automatica(estado, ofertas, buscas)
    escolhidas = escolher(ofertas, topicos, por_rodada())

    sem_topico = [o.get("titulo") for o in ofertas
                  if not (o.get("enviado_em") or "").strip() and categoria_de(o, topicos) not in topicos]
    if sem_topico:
        print("Aviso: ofertas sem tópico (preencha a categoria):", "; ".join(sem_topico[:5]))

    if teste:
        for o, cat in escolhidas:
            print(f"---- PRÉVIA [tópico: {topicos[cat]}] (nada foi enviado) ----")
            print(montar_mensagem(o), "\n")
        if not escolhidas:
            print("Nenhuma oferta pendente.")
        return
    if not dentro_do_horario():
        print("Fora do horário de postagem.")
        return
    if not escolhidas:
        print("Nenhuma oferta pendente.")
        return

    if not preparar(estado, topicos):
        return
    for i, (o, cat) in enumerate(escolhidas):
        if i:
            time.sleep(3)  # espaça as mensagens (o Telegram limita ~20 por minuto num grupo)
        try:
            r = enviar(o, estado["grupo"], estado["topicos"][cat]) or {}
            if r.get("message_id"):  # guarda o id pra poder apagar/mover depois
                ids = estado.setdefault("mensagens", {})
                ids[o.get("titulo", "")[:80]] = r["message_id"]
                if len(ids) > 300:
                    for k in list(ids)[:len(ids) - 300]:
                        ids.pop(k)
            o["enviado_em"] = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
            print(f"[{topicos[cat]}] enviado: {o.get('titulo')}")
            try:
                import assinantes
                n = assinantes.avisar(o, cat, estado, origem=(estado["grupo"], r.get("message_id")))
                if n:
                    print(f"   + alerta no privado de {n} pessoa(s)")
            except Exception as e:
                print("Alertas no privado falharam:", e)
        except Exception as e:
            print(f"[{topicos[cat]}] ERRO: {e}")
    salvar_ofertas(ofertas)
    salvar_estado(estado)


def main():
    carregar_env()
    args = sys.argv[1:]
    teste = "--teste" in args
    if not teste and not os.environ.get("TELEGRAM_TOKEN"):
        sys.exit("Configure TELEGRAM_TOKEN (no .env ou nos Secrets do GitHub)")
    if "--loop" in args:
        minutos = int(args[args.index("--loop") + 1])
        print(f"Ligado. Uma rodada a cada {minutos} min. Ctrl+C para parar.")
        while True:
            try:
                rodada()
            except SystemExit as e:
                print(e)
            except Exception as e:
                print("Erro:", e)
            time.sleep(minutos * 60)
    else:
        rodada(teste=teste)
        if not teste:
            import whatsapp
            whatsapp.talvez_enviar()


if __name__ == "__main__":
    main()
