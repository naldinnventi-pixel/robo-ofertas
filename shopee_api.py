"""Busca ofertas na API oficial de afiliados da Shopee Brasil (GraphQL).

Precisa dos secrets SHOPEE_APP_ID e SHOPEE_SECRET (o dono coloca no GitHub; nunca no código).
Teste: python shopee_api.py  -> mostra algumas ofertas sem postar nada.
"""
import chance_venda
import hashlib, json, os, re, time, urllib.request

URL = "https://open-api.affiliate.shopee.com.br/graphql"

BUSCAS = ["teclado mecanico", "mouse gamer", "headset gamer", "monitor gamer", "ssd nvme", "memoria ram ddr4",
          "placa de video", "webcam full hd", "microfone condensador", "cadeira gamer", "mousepad gamer",
          "controle sem fio", "fone bluetooth", "smartwatch", "carregador turbo", "power bank",
          "hub usb c", "suporte monitor", "roteador wifi", "pendrive 64gb", "led rgb setup", "notebook",
          # casa, TV e eletro: entram só com promoção forte (chance_venda.desconto_minimo)
          "smart tv", "air fryer", "aspirador robo", "ventilador", "cafeteira", "luminaria led", "organizador",
          "jogo de cama", "panela antiaderente", "liquidificador", "decoracao sala", "micro-ondas"]

CAMPOS = ("itemId productName priceMin priceMax priceDiscountRate imageUrl offerLink productLink "
          "sales commissionRate ratingStar shopName")


def configurada():
    return bool(os.environ.get("SHOPEE_APP_ID") and os.environ.get("SHOPEE_SECRET"))


def consultar(query):
    app, segredo = os.environ["SHOPEE_APP_ID"].strip(), os.environ["SHOPEE_SECRET"].strip()
    corpo = json.dumps({"query": query}, separators=(",", ":"))
    ts = str(int(time.time()))
    assinatura = hashlib.sha256((app + ts + corpo + segredo).encode()).hexdigest()
    req = urllib.request.Request(URL, data=corpo.encode(), method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={app}, Timestamp={ts}, Signature={assinatura}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.loads(r.read().decode())
    if resp.get("errors"):
        raise RuntimeError(f"Shopee API: {resp['errors'][0].get('message')}")
    return resp["data"]


def ofertas_por_palavra(palavra, limite=20):
    palavra = palavra.replace('"', "")
    q = ('query{productOfferV2(keyword:"%s", sortType:2, page:1, limit:%d){nodes{%s}}}' % (palavra, limite, CAMPOS))
    return consultar(q)["productOfferV2"]["nodes"] or []


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def buscar(estado, ofertas, conhecidos, desconto_min=20, maximo=4, buscas_por_rodada=3):
    """Devolve ofertas novas no mesmo formato da planilha (ml_id = 'shp_<itemId>')."""
    if not configurada():
        return []
    sh = estado.setdefault("shopee", {})
    i = sh.get("busca_idx", 0)
    titulos = {(o.get("titulo") or "").strip().lower()[:60] for o in ofertas}
    achados = []
    for k in range(buscas_por_rodada):
        palavra = BUSCAS[(i + k) % len(BUSCAS)]
        nodes = None
        for tentativa in range(5):  # a API às vezes responde "System Error" e funciona na tentativa seguinte
            try:
                nodes = ofertas_por_palavra(palavra)
                break
            except Exception as e:
                print(f"[shopee] {palavra} (tentativa {tentativa + 1}): {e}")
                time.sleep(4 + 2 * tentativa)
        if nodes is None:
            continue
        print(f"[shopee] {palavra} → {len(nodes)} produtos")
        for n in nodes:
            pid = f"shp_{n.get('itemId')}"
            desconto = int(_num(n.get("priceDiscountRate")))
            preco = _num(n.get("priceMin"))
            titulo = re.sub(r"\s+", " ", n.get("productName") or "").strip()
            if (not titulo or preco <= 0 or desconto < chance_venda.desconto_minimo(titulo, desconto_min) or pid in conhecidos
                    or titulo.lower()[:60] in titulos or _num(n.get("ratingStar")) and _num(n.get("ratingStar")) < 4.3):
                continue
            nota = chance_venda.nota(titulo, preco, desconto, _num(n.get("sales")), _num(n.get("ratingStar")))
            achados.append((nota, _num(n.get("sales")), n, pid, titulo, preco, desconto))
    if len(achados) < maximo * 2:  # complementa com a lista geral de ofertas da Shopee, paginando
        pg = sh.get("geral_pg", 1)
        try:
            q = 'query{productOfferV2(sortType:2, page:%d, limit:50){nodes{%s}}}' % (pg, CAMPOS)
            nodes = consultar(q)["productOfferV2"]["nodes"] or []
            print(f"[shopee] lista geral p.{pg} → {len(nodes)} produtos")
            sh["geral_pg"] = pg + 1 if nodes and pg < 20 else 1
            for n in nodes:
                pid = f"shp_{n.get('itemId')}"
                desconto = int(_num(n.get("priceDiscountRate")))
                preco = _num(n.get("priceMin"))
                titulo = re.sub(r"\s+", " ", n.get("productName") or "").strip()
                if (not titulo or preco <= 0 or desconto < chance_venda.desconto_minimo(titulo, desconto_min)
                        or pid in conhecidos or titulo.lower()[:60] in titulos
                        or (_num(n.get("ratingStar")) and _num(n.get("ratingStar")) < 4.3)):
                    continue
                nota = chance_venda.nota(titulo, preco, desconto, _num(n.get("sales")), _num(n.get("ratingStar")))
                achados.append((nota, _num(n.get("sales")), n, pid, titulo, preco, desconto))
        except Exception as e:
            print("[shopee] lista geral:", e)
    sh["busca_idx"] = (i + buscas_por_rodada) % len(BUSCAS)
    achados.sort(key=lambda a: (a[0], a[1]), reverse=True)
    novas = []
    for nota, _, n, pid, titulo, preco, desconto in chance_venda.escolher(achados, lambda a: a[4], maximo):
        de = preco / (1 - desconto / 100) if desconto < 95 else 0
        novas.append({
            "categoria": "", "titulo": titulo[:120], "preco_de": f"{de:.2f}".replace(".", ",") if de else "",
            "preco_por": f"{preco:.2f}".replace(".", ","), "cupom": "",
            "link_afiliado": n.get("offerLink") or n.get("productLink"), "imagem_url": n.get("imageUrl") or "",
            "enviado_em": "", "ml_id": pid})
    return novas


if __name__ == "__main__":
    import bot
    bot.carregar_env()
    if not configurada():
        raise SystemExit("Faltam os secrets SHOPEE_APP_ID e SHOPEE_SECRET.")
    for o in buscar({}, [], set(), maximo=6, buscas_por_rodada=3):
        print(o["titulo"][:60], "|", o["preco_de"], "->", o["preco_por"], "|", o["link_afiliado"])
