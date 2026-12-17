"""Nota de 'chance de venda' de uma oferta (0 a 100), usada pra escolher o que postar no ML e na Shopee.

Leva em conta: desconto, faixa de preço (compra por impulso vende mais), vendas e nota (Shopee),
e o tipo de produto. Tech/PC continua sendo o foco do grupo, mas casa, TV, decoração e
eletrodomésticos entram quando a promoção é realmente boa (desconto maior).
"""
import math, re

TECH = re.compile(r"(placa de v[íi]deo|rtx|gtx|radeon|ryzen|intel|processador|ssd|nvme|mem[óo]ria|ddr\d|fonte|teclado|"
                  r"mouse|headset|monitor|gabinete|cadeira gamer|notebook|console|playstation|ps5|xbox|nintendo|switch|"
                  r"controle|webcam|microfone|roteador|hd externo|pendrive|cooler|mousepad|placa-m[ãa]e|gamer|"
                  r"fone|smartwatch|tablet|celular|smartphone|caixa de som|power ?bank|carregador)", re.I)
CASA = re.compile(r"(smart ?tv|\btv\b|televis|air ?fryer|fritadeira|geladeira|refrigerador|micro-?ondas|lava|"
                  r"aspirador|rob[ôo] aspirador|ventilador|ar[- ]condicionado|cafeteira|liquidificador|batedeira|"
                  r"panela|jogo de cama|toalha|lumin[áa]ria|lustre|abajur|decora|quadro|tapete|cortina|organizador|"
                  r"fog[ãa]o|cooktop|forno|purificador|ferro de passar|sanduicheira|mixer|processador de alimentos)", re.I)
RUIM = re.compile(r"(gift ?card|cart[ãa]o presente|pe[çc]a de reposi|refil|capinha|pel[íi]cula)", re.I)


def tipo(titulo):
    if TECH.search(titulo or ""):
        return "tech"
    if CASA.search(titulo or ""):
        return "casa"
    return "outro"


def desconto_minimo(titulo, base=20):
    """Tech entra a partir do desconto base; casa/TV/eletro precisam de +10 pontos; o resto, +15."""
    t = tipo(titulo)
    return base if t == "tech" else base + 10 if t == "casa" else base + 15


def nota(titulo, preco, desconto, vendas=0, estrelas=0):
    if RUIM.search(titulo or "") or preco <= 0:
        return 0
    n = min(desconto, 70) * 0.9                       # até 63 pontos pelo desconto
    if 25 <= preco <= 350:                             # faixa que mais vende por impulso
        n += 15
    elif preco <= 1500:
        n += 8
    elif preco <= 4000:
        n += 3
    if vendas:
        n += min(12, 3 * math.log10(1 + vendas))       # produto que já vende bem
    if estrelas:
        n += 5 if estrelas >= 4.7 else 2 if estrelas >= 4.5 else 0
    t = tipo(titulo)
    n += 8 if t == "tech" else 4 if t == "casa" else 0
    return round(n, 1)


GENERICAS = {"bivolt", "preto", "branco", "kit", "jogo", "novo", "original", "sem", "com", "para", "portatil",
             "portátil", "eletrica", "elétrica", "profissional", "premium", "promoção"}
LIMITE_TIPO = {"tech": 99, "casa": 2, "outro": 1}


def chave(titulo):
    """Palavras que dizem o que o produto é (das 4 primeiras), pra não postar 3 lavadoras seguidas."""
    t = re.sub(r"mouse ?pad|desk ?pad", "mousepad", (titulo or "").lower())
    ws = re.findall(r"[a-zà-ú0-9]+", t)[:4]
    k = {w for w in ws if len(w) >= 5 and w not in GENERICAS}
    for a, b in (("parafusadeira", "furadeira"), ("lavadora", "jato")):
        if a in k or b in k:
            k |= {a, b}
    return k


def escolher(itens, titulo_de, maximo):
    """Pega os melhores (já ordenados por nota) sem repetir o mesmo tipo de produto."""
    usados, por_tipo, saida = [], {}, []
    for it in itens:
        t = titulo_de(it)
        k, tp = chave(t), tipo(t)
        if any(k & u for u in usados) or por_tipo.get(tp, 0) >= LIMITE_TIPO[tp]:
            continue
        usados.append(k or {t.lower()[:20]})
        por_tipo[tp] = por_tipo.get(tp, 0) + 1
        saida.append(it)
        if len(saida) >= maximo:
            break
    return saida
