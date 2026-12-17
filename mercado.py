"""O "cérebro" do bot do TikTok: escolhe o produto que mais tende a dar dinheiro e aprende com os resultados.

Como decide (nota = comissão esperada em R$ x chance de venda x peso aprendido):
  1. Comissão em R$: preço x taxa de comissão (a Shopee informa a taxa de cada produto; ML/Amazon: estimativa).
  2. Chance de venda: produto que já vende muito, nota alta, preço de impulso (R$ 20-150) e desconto real.
  3. Peso aprendido: depois que os vídeos rodam, o robô lê as visualizações de cada um no TikTok e passa a
     preferir as categorias e os ganchos que o público mais assiste. 20% das vezes ele testa algo novo,
     pra não ficar preso numa coisa só.
"""
import math, os, random, re, time
from datetime import datetime, timedelta

import bot, chance_venda

# categorias que mais vendem em vídeo de achadinho (impulso, efeito "uau", resolve problema)
BUSCAS_TIKTOK = ["achadinhos casa", "organizador gaveta", "gadget cozinha", "mini ventilador portatil",
                 "power bank magnetico", "cabo 3 em 1", "suporte celular carro", "fone bluetooth",
                 "luminaria sensor presenca", "fita led rgb", "mini aspirador portatil", "caixa de som bluetooth",
                 "teclado mecanico", "mouse sem fio", "smartwatch", "ring light", "garrafa termica",
                 "mixer portatil", "seladora embalagem", "kit ferramentas", "parafusadeira", "mochila notebook",
                 "projetor portatil", "camera wifi", "controle gamer celular", "headset gamer"]
TAXA_PADRAO = {"ml": float(os.environ.get("ML_COMISSAO", 0.05)), "amazon": float(os.environ.get("AMAZON_COMISSAO", 0.04)),
               "kabum": 0.03, "shopee": 0.06}
EXPLORAR = 0.2


def _num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def chance(preco, desconto, vendas, estrelas):
    """Chance relativa de alguém comprar pelo vídeo. Cai rápido com o preço: achadinho vende por impulso."""
    p = 1 / (1 + (preco / 150) ** 2)                         # R$ 60 ≈ 0,86 | R$ 300 ≈ 0,2 | R$ 2.000 ≈ 0,006
    p *= 1 + min(1.0, 0.2 * math.log10(1 + vendas))          # prova social
    p *= 1 + min(0.3, desconto / 200)
    p *= 1.1 if estrelas >= 4.7 else 1
    return p


def categoria(titulo):
    import video_nativo
    return bot.categoria_de({"titulo": titulo, "categoria": ""}, video_nativo.TOPICOS_TODOS)


def pesos(estado, chave):
    """Peso de cada categoria/gancho pelas visualizações reais (média com 'freio' pra poucos dados)."""
    posts = [p for p in (estado.get("tiktok") or {}).get("posts", []) if p.get("views") is not None]
    if len(posts) < 4:
        return {}
    media = sum(p["views"] for p in posts) / len(posts) or 1
    grupos = {}
    for p in posts:
        grupos.setdefault(p.get(chave), []).append(p["views"])
    return {k: ((sum(v) + 2 * media) / (len(v) + 2)) / media for k, v in grupos.items()}


def candidatos_shopee(estado, n_buscas=3):
    import shopee_api
    if not shopee_api.configurada():
        return []
    tk = estado.setdefault("tiktok", {})
    i = tk.get("busca_idx", 0)
    saida = []
    for k in range(n_buscas):
        palavra = BUSCAS_TIKTOK[(i + k) % len(BUSCAS_TIKTOK)]
        q = ('query{productOfferV2(keyword:"%s", sortType:2, page:1, limit:30){nodes{%s}}}'
             % (palavra, shopee_api.CAMPOS))
        try:
            nodes = shopee_api.consultar(q)["productOfferV2"]["nodes"] or []
        except Exception as e:
            print("[mercado] shopee", palavra, e)
            continue
        for n in nodes:
            titulo = re.sub(r"\s+", " ", n.get("productName") or "").strip()
            preco = _num(n.get("priceMin"))
            if not titulo or preco <= 0 or not n.get("imageUrl") or chance_venda.RUIM.search(titulo):
                continue
            if _num(n.get("ratingStar")) and _num(n.get("ratingStar")) < 4.4:
                continue
            desconto = int(_num(n.get("priceDiscountRate")))
            de = preco / (1 - desconto / 100) if 0 < desconto < 95 else 0
            saida.append({"pid": f"shp_{n.get('itemId')}", "titulo": titulo[:120], "preco": preco,
                          "preco_de": de, "desconto": desconto, "vendas": _num(n.get("sales")),
                          "estrelas": _num(n.get("ratingStar")), "taxa": _num(n.get("commissionRate")) or TAXA_PADRAO["shopee"],
                          "link": n.get("offerLink") or n.get("productLink"), "imagem": n.get("imageUrl"), "loja": "shopee"})
    tk["busca_idx"] = (i + n_buscas) % len(BUSCAS_TIKTOK)
    return saida


def candidatos_planilha(horas=72):
    """Ofertas boas que o grupo já postou (ML, Amazon, KaBuM!...)."""
    limite = datetime.now(bot.FUSO) - timedelta(hours=horas)
    saida = []
    for o in bot.ler_ofertas():
        try:
            quando = datetime.strptime(o.get("enviado_em", ""), "%Y-%m-%d %H:%M").replace(tzinfo=bot.FUSO)
        except ValueError:
            continue
        preco = bot.numero(o.get("preco_por"))
        if quando < limite or not preco or not (o.get("imagem_url") or "").startswith("http"):
            continue
        de = bot.numero(o.get("preco_de"))
        loja = (bot.loja_de(o.get("link_afiliado")) or ("ml", ""))[0]
        saida.append({"pid": o.get("ml_id") or o.get("link_afiliado"), "titulo": o["titulo"], "preco": preco,
                      "preco_de": de, "desconto": round((1 - preco / de) * 100) if de and de > preco else 0,
                      "vendas": 0, "estrelas": 0, "taxa": TAXA_PADRAO.get(loja, 0.04),
                      "link": o.get("link_afiliado"), "imagem": o.get("imagem_url"), "loja": loja})
    return saida


def nota(c, peso_cat):
    return c["preco"] * c["taxa"] * chance(c["preco"], c["desconto"], c["vendas"], c["estrelas"]) * peso_cat


def escolher(estado, rnd=None):
    """Devolve o melhor produto pra virar vídeo agora (ou None)."""
    rnd = rnd or random.Random()
    tk = estado.setdefault("tiktok", {})
    usados = {k: v for k, v in tk.get("usados", {}).items() if time.time() - v < 30 * 86400}
    tk["usados"] = usados
    cands = [c for c in candidatos_shopee(estado) + candidatos_planilha() if c["pid"] not in usados]
    if not cands:
        return None
    pc = pesos(estado, "cat")
    for c in cands:
        c["cat"] = categoria(c["titulo"])
        c["nota"] = nota(c, pc.get(c["cat"], 1.0))
    cands.sort(key=lambda c: c["nota"], reverse=True)
    if pc and rnd.random() < EXPLORAR:  # testa uma categoria que ainda tem pouco dado
        poucas = [c for c in cands[:40] if c["cat"] not in pc]
        if poucas:
            return poucas[0]
    return cands[0]


def escolher_gancho(estado, opcoes, rnd):
    pg = pesos(estado, "gancho")
    if not pg or rnd.random() < EXPLORAR:
        return rnd.randrange(len(opcoes))
    return max(range(len(opcoes)), key=lambda i: pg.get(i, 1.0) + rnd.random() * 0.05)


def atualizar_metricas(estado):
    """Lê as visualizações dos vídeos no TikTok e liga cada um ao post que o robô fez."""
    import tiktok_api
    tk = estado.get("tiktok") or {}
    if not tiktok_api.conectado(estado) or "video.list" not in tk.get("escopos", "video.list"):
        return
    try:
        videos = tiktok_api.meus_videos(estado)
    except Exception as e:
        print("[mercado] métricas:", e)
        return
    por_id = {v["id"]: v for v in videos}
    ligados = {p.get("video_id") for p in tk.get("posts", [])}
    for p in sorted(tk.get("posts", []), key=lambda p: p["quando"]):
        if not p.get("video_id"):  # rascunho: o vídeo aparece quando você publica; liga pelo horário
            livres = [v for v in videos if v["id"] not in ligados and
                      p["quando"] - 600 <= v.get("create_time", 0) <= p["quando"] + 3 * 86400]
            if livres:
                v = min(livres, key=lambda v: v["create_time"])
                p["video_id"] = v["id"]
                ligados.add(v["id"])
        v = por_id.get(p.get("video_id"))
        if v and time.time() - v.get("create_time", 0) > 24 * 3600:  # só conta depois de 1 dia no ar
            p["views"] = v.get("view_count", 0)
            p["likes"] = v.get("like_count", 0)
