"""3 vídeos de divulgação por dia (TikTok / Reels) mostrando o grupo Rattech Promos:
  1) "grupo"  - ofertas de PC que saíram no grupo + convite
  2) "alertas" - o robô que avisa no privado quando sai oferta da categoria que a pessoa quer
  3) "top3"   - contagem 3, 2, 1 dos melhores achados de tecnologia do dia

python video_divulga.py  -> midia/divulga_1.mp4 ... divulga_3.mp4 + legendas (uma por conta) e manda pro dono.
"""
import os, random
from datetime import datetime, timedelta
from PIL import Image, ImageDraw

import bot, video
import video_nativo as vn
import ofertas_diario as od

PASTA = os.path.dirname(os.path.abspath(__file__))
W, H = vn.W, vn.H
AZUL, ESCURO, VERDE = (34, 211, 238), (11, 18, 32), (37, 211, 102)
GRUPO = "Rattech Promos"
BOT = "@achadinhos_tecno_bot"


def ofertas_tech(estado, maximo=6):
    """Ofertas de tecnologia das últimas 48h, com foto, melhor desconto primeiro, evitando as já usadas."""
    limite = datetime.now(od.FUSO) - timedelta(hours=48)
    usados = set(estado.get("em_divulga", []))
    lista = []
    for o in bot.ler_ofertas():
        try:
            quando = datetime.strptime(o.get("enviado_em", ""), "%Y-%m-%d %H:%M").replace(tzinfo=od.FUSO)
        except ValueError:
            continue
        if quando < limite or not (o.get("imagem_url") or "").startswith("http") or not bot.numero(o.get("preco_por")):
            continue
        if bot.categoria_de(o, vn.TOPICOS_TODOS) not in vn.TEMAS_PC:
            continue
        lista.append(o)
    lista.sort(key=lambda o: (o.get("link_afiliado") not in usados, od.desconto(o)), reverse=True)
    return lista[:maximo]


def fotos_de(ofertas):
    fotos = []
    for o in ofertas:
        try:
            fotos.append(video.baixar_imagem(o["imagem_url"]))
        except Exception as e:
            print("sem foto:", o["titulo"][:40], e)
            fotos.append(None)
    return fotos


def tela_texto(linhas, sub=None, fundo=ESCURO, destaque=None):
    img = Image.new("RGB", (W, H), fundo)
    d = ImageDraw.Draw(img)
    tam = 96 if max(len(l) for l in linhas.split("\n")) <= 20 else 80
    vn.texto_contorno(d, linhas, W // 2, 700, tam=tam)
    if sub:
        vn.caixa_texto(d, sub, W // 2, 1150, tam=58, fundo=destaque or AZUL, cor=ESCURO)
    return img


def convite(sub="Grátis no Telegram"):
    img = Image.new("RGB", (W, H), ESCURO)
    d = ImageDraw.Draw(img)
    vn.texto_contorno(d, "Entra no grupo\n" + GRUPO, W // 2, 560, tam=100, cor=(255, 255, 255))
    y = vn.caixa_texto(d, sub, W // 2, 900, tam=60, fundo=AZUL, cor=ESCURO)
    y = vn.caixa_texto(d, "Ofertas de PC todo dia", W // 2, y + 40, tam=56)
    vn.caixa_texto(d, "Link na bio", W // 2, y + 120, tam=70, fundo=(235, 30, 40), cor=(255, 255, 255))
    return img


def etiqueta(img, texto, y=110, fundo=AZUL, cor=ESCURO):
    img = img.copy()
    vn.caixa_texto(ImageDraw.Draw(img), texto, W // 2, y, tam=50, fundo=fundo, cor=cor)
    return img


# ---------------------------------------------------------------- 1) grupo
def video_grupo(ofertas, fotos, rnd):
    ganchos = ["Para de pagar caro\nno seu setup", "Onde eu acho peça\nde PC barata", "Seu próximo upgrade\nestá aqui"]
    planos = [(tela_texto(rnd.choice(ganchos)), 1.8, 1.05)]
    for o, f in list(zip(ofertas, fotos))[:3]:
        com = etiqueta(vn.cena_produto(o, f, rnd, True), "Saiu hoje no grupo")
        planos += [(vn.cena_produto(o, f, rnd, False), 0.7, 1.07), (com, 1.7, 1.05)]
    planos.append((convite(), 2.6, 1.03))
    return planos


# ---------------------------------------------------------------- 2) alertas
def _chat(bolhas, botoes=None, alerta=None):
    """Desenha uma conversa simples com o robô (fundo escuro, bolhas)."""
    img = Image.new("RGB", (W, H), (14, 22, 33))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, 190), fill=(23, 33, 46))
    d.ellipse((60, 55, 140, 135), fill=AZUL)
    d.text((100, 95), "R", font=video.fonte("black", 50), fill=ESCURO, anchor="mm")
    d.text((170, 60), "Robô Rattech Promos", font=video.fonte("extra", 44), fill=(255, 255, 255))
    d.text((170, 118), "bot", font=video.fonte("medium", 34), fill=(140, 160, 180))
    y = 260
    f = video.fonte("medium", 44)
    for lado, texto in bolhas:
        linhas = video.quebrar(d, texto, f, 700)
        alt = len(linhas) * 58 + 40
        larg = max(d.textlength(l, font=f) for l in linhas) + 60
        x0 = W - 60 - larg if lado == "eu" else 60
        d.rounded_rectangle((x0, y, x0 + larg, y + alt), 30, fill=(43, 82, 120) if lado == "eu" else (33, 45, 60))
        for i, l in enumerate(linhas):
            d.text((x0 + 30, y + 20 + i * 58), l, font=f, fill=(255, 255, 255))
        y += alt + 30
    if botoes:
        fb = video.fonte("bold", 40)
        for i, (txt, marcado) in enumerate(botoes):
            col, lin = i % 2, i // 2
            x0, y0 = 60 + col * 490, y + lin * 110
            d.rounded_rectangle((x0, y0, x0 + 470, y0 + 90), 20, fill=(43, 82, 120) if marcado else (33, 45, 60))
            if marcado:
                d.line([(x0 + 30, y0 + 47), (x0 + 48, y0 + 65), (x0 + 80, y0 + 28)], fill=VERDE, width=9)
            d.text((x0 + (100 if marcado else 40), y0 + 22), txt, font=fb, fill=(255, 255, 255))
        y += ((len(botoes) + 1) // 2) * 110 + 30
    if alerta:
        o, foto = alerta
        d.rounded_rectangle((60, y, W - 60, y + 900), 30, fill=(33, 45, 60))
        d.text((100, y + 30), "NOVA OFERTA na sua categoria", font=video.fonte("black", 44), fill=AZUL)
        if foto is not None:
            ft = foto.convert("RGB")
            esc = min(860 / ft.width, 520 / ft.height)
            ft = ft.resize((int(ft.width * esc), int(ft.height * esc)))
            caixa = Image.new("RGB", (880, 540), (255, 255, 255))
            caixa.paste(ft, ((880 - ft.width) // 2, (540 - ft.height) // 2))
            img.paste(caixa, (100, y + 100))
        d.text((100, y + 670), vn.nome_curto(o["titulo"]), font=video.fonte("extra", 46), fill=(255, 255, 255))
        de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
        if de and de > por:
            d.text((100, y + 740), "De " + bot.reais(de), font=video.fonte("bold", 40), fill=(160, 170, 185))
        d.text((100, y + 795), "Por " + bot.reais(por), font=video.fonte("black", 62), fill=(255, 222, 0))
    return img


def video_alertas(ofertas, fotos, rnd):
    o, f = ofertas[0], fotos[0]
    cat = bot.categoria_de(o, vn.TOPICOS_TODOS)
    nomes = {"placas": "Placa de vídeo", "processadores": "Processador", "perifericos": "Periféricos",
             "monitores": "Monitores", "memoria": "Memória RAM", "armazenamento": "SSD e HD",
             "notebooks": "Notebooks", "setup": "Setup", "placamae": "Placa-mãe", "fontes": "Fontes",
             "consoles": "Consoles"}
    alvo = nomes.get(cat, "Periféricos")
    opcoes = [alvo] + [n for n in ["Placa de vídeo", "Monitores", "Periféricos", "SSD e HD"] if n != alvo][:3]
    pedido = "/start"
    menu = "Escolha o que você quer receber aqui no privado:"
    planos = [
        (tela_texto("Esse robô me avisa\nquando o que eu quero\nfica barato"), 2.0, 1.05),
        (_chat([("eu", pedido)]), 0.9, 1.0),
        (_chat([("eu", pedido), ("bot", menu)], [(n, False) for n in opcoes]), 1.3, 1.0),
        (_chat([("eu", pedido), ("bot", menu)], [(n, i == 0) for i, n in enumerate(opcoes)]), 1.3, 1.02),
        (etiqueta(_chat([("bot", "Pronto! Te aviso quando sair oferta de " + alvo + ".")], alerta=(o, f)),
                  "Chegou no meu privado", y=1700, fundo=(235, 30, 40), cor=(255, 255, 255)), 2.6, 1.04),
        (tela_texto("Você escolhe as categorias\ne o robô te avisa", "Grátis"), 1.8, 1.03),
        (convite("Mande /start no robô do grupo"), 2.6, 1.03),
    ]
    return planos


# ---------------------------------------------------------------- 3) top 3
def video_top3(ofertas, fotos, rnd):
    planos = [(tela_texto("Top 3 achados de PC\nde hoje"), 1.6, 1.05)]
    trio = list(zip(ofertas, fotos))[:3][::-1]  # 3, 2, 1
    for pos, (o, f) in zip((3, 2, 1), trio):
        num = Image.new("RGB", (W, H), ESCURO)
        vn.texto_contorno(ImageDraw.Draw(num), str(pos), W // 2, 650, tam=420, cor=AZUL)
        planos += [(num, 0.5, 1.1), (vn.cena_produto(o, f, rnd, True), 2.0, 1.05)]
    planos.append((convite(), 2.6, 1.03))
    return planos


def legendas(tipo, ofertas):
    itens = " | ".join(f"{vn.nome_curto(o['titulo'])} por {bot.reais(bot.numero(o['preco_por']))}" for o in ofertas[:3])
    tags = "#pcgamer #setupgamer #promoção #ofertas #hardware #placadevideo #tecnologia"
    texto = {
        "grupo": f"Peça de PC com desconto de verdade, todo dia. Hoje teve: {itens}.",
        "alertas": "Você escolhe as categorias (placa de vídeo, monitor, periféricos...) e o robô te avisa no "
                   "privado quando sai oferta. É grátis.",
        "top3": f"Top 3 achados de tecnologia de hoje: {itens}.",
    }[tipo]
    return {
        "rattechpromos": f"{texto}\n\n📲 Entra no grupo Rattech Promos no Telegram ou no canal do WhatsApp (links na bio).\n"
                         f"Preços podem mudar. Links de afiliado.\n\n#rattechpromos {tags}",
        "rattech": f"{texto}\n\n🤖 O robô de ofertas é um projeto da Rattech: automação feita sob medida.\n"
                   f"Quer um robô ou sistema para o seu negócio? Chama no direct.\n"
                   f"📲 O grupo é o Rattech Promos no Telegram (link no perfil @rattechpromos).\n\n#rattech {tags} #automação",
        "pessoal": f"{texto}\n\nCriei esse grupo e o robô de ofertas do zero 🔥 "
                   f"Procura por Rattech Promos no Telegram ou no WhatsApp, ou veja os links no @rattechpromos.\n\n{tags}",
    }


def main():
    bot.carregar_env()
    estado = bot.ler_estado()
    ofertas = ofertas_tech(estado)
    if len(ofertas) < 3:
        print("Poucas ofertas de tecnologia nas últimas 48h; sem vídeos de divulgação hoje.")
        return
    fotos = fotos_de(ofertas)
    rnd = random.Random(datetime.now().strftime("%Y%m%d") + "divulga")
    arquivos = []
    for n, (tipo, func, ofs) in enumerate([
            ("grupo", video_grupo, ofertas[:3]),
            ("alertas", video_alertas, ofertas[3:4] or ofertas[:1]),
            ("top3", video_top3, (ofertas[3:6] if len(ofertas) >= 6 else ofertas[:3]))], start=1):
        idx = [ofertas.index(o) for o in ofs]
        saida = os.path.join(PASTA, "midia", f"divulga_{n}.mp4")
        vn.montar(func(ofs, [fotos[i] for i in idx], rnd), saida)  # cada vídeo com uma trilha diferente
        leg = legendas(tipo, ofs)
        for conta, txt in leg.items():
            caminho = os.path.join(PASTA, "midia", f"divulga_{n}_{conta}.txt")
            open(caminho, "w", encoding="utf-8").write(txt)
            arquivos.append(f"midia/divulga_{n}_{conta}.txt")
        arquivos.append(f"midia/divulga_{n}.mp4")
        print(f"vídeo {n} ({tipo}) pronto")
    estado["em_divulga"] = (estado.get("em_divulga", []) + [o.get("link_afiliado") for o in ofertas])[-300:]
    bot.salvar_estado(estado)
    video.guardar_no_repo(arquivos + ["estado.json", "midia/trilhas/ultimas.txt"], "vídeos de divulgação de hoje")
    dono = os.environ.get("TELEGRAM_DONO") or estado.get("dono")
    if dono:
        import publicar
        for n in (1, 2, 3):
            leg = open(os.path.join(PASTA, "midia", f"divulga_{n}_rattechpromos.txt"), encoding="utf-8").read()
            publicar.enviar_video_telegram(os.path.join(PASTA, "midia", f"divulga_{n}.mp4"),
                                           f"Divulgação {n}/3\n\n" + leg, dono)


if __name__ == "__main__":
    main()
