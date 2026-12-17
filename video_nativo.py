"""Vídeo de ofertas no estilo "feito no celular": foto do produto em tela cheia, texto solto
no estilo do editor do TikTok, círculo vermelho desenhado à mão no preço, cortes secos e zoom.

python video_nativo.py  -> midia/nativo.mp4 + midia/nativo_legenda.txt (e manda pro dono no Telegram)
"""
import json, math, os, random, re, subprocess, tempfile
from datetime import datetime
from PIL import Image, ImageDraw, ImageFilter

import bot, video, ofertas_diario as od

PASTA = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
FPS = 30

GANCHOS = ["Gente, olha o preço\ndisso aqui!", "Achei umas ofertas\nabsurdas hoje", "Não acreditei\nnesse preço", "Se liga nesses\nachados de hoje", "Seu setup merece\nesse upgrade"]
REACOES = ["Tá de graça!", "Corre que acaba!", "Menor preço que já vi", "Tá muito barato!",
           "Achado do dia", "Preço de Black Friday", "Vale cada centavo"]

# tópicos de computador/setup têm prioridade nos vídeos (pedido do dono, 16/12)
TEMAS_PC = {"placas", "processadores", "placamae", "memoria", "armazenamento", "fontes", "perifericos",
            "monitores", "setup", "notebooks", "consoles"}
TOPICOS_TODOS = ["placas", "processadores", "placamae", "memoria", "armazenamento", "fontes", "perifericos",
                 "monitores", "consoles", "setup", "notebooks", "eletronicos", "casa", "moda", "geral"]
LIGACOES = {"de", "da", "do", "das", "dos", "com", "para", "pra", "e", "em", "na", "no", "c/", "-", "|", "+"}


def escolher(ofertas, ja_usados, maximo=4):
    """Ofertas das últimas 24h que ainda não apareceram em nenhum vídeo, com computador na frente."""
    from datetime import timedelta
    limite = datetime.now(od.FUSO) - timedelta(hours=24)
    novas = []
    for o in ofertas:
        try:
            quando = datetime.strptime(o.get("enviado_em", ""), "%Y-%m-%d %H:%M").replace(tzinfo=od.FUSO)
        except ValueError:
            continue
        if quando < limite or not bot.numero(o.get("preco_por")) or o.get("link_afiliado") in ja_usados:
            continue
        if not (o.get("imagem_url") or "").startswith("http"):
            continue
        novas.append(o)
    def chave(o):
        pc = bot.categoria_de(o, TOPICOS_TODOS) in TEMAS_PC
        return (pc, od.desconto(o))
    novas.sort(key=chave, reverse=True)
    return novas[:maximo]


def nome_curto(titulo):
    """Nome curto e bem escrito: até 5 palavras, sem terminar em "de", "com" etc."""
    palavras = []
    for p in titulo.replace("|", " ").split():
        palavras.append(p)
        if len(palavras) >= 5:
            break
    while palavras and palavras[-1].lower() in LIGACOES:
        palavras.pop()
    nome = " ".join(palavras)
    # capitaliza só a primeira letra das palavras todas minúsculas ou TODAS MAIÚSCULAS (exceto siglas curtas)
    siglas = re.compile(r"^(fhd|uhd|qhd|hd|rgb|ssd|hdd|usb|led|rtx|gtx|rx|amd|ddr\d|nvme|ips|va|tws|hdmi|pc|tv|"
                        r"\d+(gb|tb|mb|w)|m\.2)$", re.I)
    def ajeita(i, p):
        acentos = {"video": "Vídeo", "memoria": "Memória", "ram": "RAM", "teclado": "Teclado", "audio": "Áudio",
                   "fone": "Fone", "sem": "sem", "mae": "Mãe", "mãe": "Mãe", "camera": "Câmera", "relogio": "Relógio",
                   "eletrico": "Elétrico", "eletrica": "Elétrica", "tenis": "Tênis", "cafe": "Café", "pó": "Pó"}
        if p.lower() in acentos:
            r = acentos[p.lower()]
            return r if (i == 0 or r.isupper() or r in ("RAM",)) else (r.lower() if r == "sem" else r)
        if siglas.match(p):
            return p.upper()
        if re.match(r"^\d+hz$", p, re.I):
            return p[:-2] + "Hz"
        if i > 0 and p.lower() in LIGACOES:
            return p.lower()
        if p.isupper() and len(p) > 3:
            return p.capitalize()
        return p
    return " ".join(ajeita(i, p) for i, p in enumerate(nome.split()))


def caixa_texto(d, txt, cx, y, tam=64, fundo=(255, 255, 255), cor=(0, 0, 0), peso="extra"):
    """Texto com fundo arredondado, igual ao estilo 'fundo' do editor do TikTok. Centralizado em cx."""
    f = video.fonte(peso, tam)
    linhas = txt.split("\n")
    alt = int(tam * 1.32)
    for i, ln in enumerate(linhas):
        b = d.textbbox((0, 0), ln, font=f)
        w = b[2] - b[0]
        x0 = cx - w // 2 - 26
        yy = y + i * alt
        d.rounded_rectangle((x0, yy, x0 + w + 52, yy + alt), 18, fill=fundo)
        d.text((x0 + 26 - b[0], yy + (alt - (b[3] - b[1])) // 2 - b[1]), ln, font=f, fill=cor)
    return y + len(linhas) * alt


def texto_contorno(d, txt, cx, y, tam=92, cor=(255, 255, 255)):
    f = video.fonte("black", tam)
    for i, ln in enumerate(txt.split("\n")):
        b = d.textbbox((0, 0), ln, font=f)
        x = cx - (b[2] - b[0]) // 2 - b[0]
        d.text((x, y + i * int(tam * 1.15)), ln, font=f, fill=cor, stroke_width=9, stroke_fill=(0, 0, 0))


def circulo_mao(d, caixa, rnd, cor=(235, 30, 40)):
    x0, y0, x1, y1 = caixa
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 60, (y1 - y0) / 2 + 45
    pts, inicio = [], rnd.uniform(0, math.pi)
    for k in range(70):
        a = inicio + k / 60 * 2 * math.pi
        r = 1 + rnd.uniform(-0.03, 0.03) + 0.06 * (k / 70)
        pts.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
    d.line(pts, fill=cor, width=11, joint="curve")


def riscar(d, caixa, rnd, cor=(235, 30, 40)):
    x0, y0, x1, y1 = caixa
    d.line([(x0 - 8, (y0 + y1) / 2 + rnd.randint(-6, 6)), (x1 + 8, (y0 + y1) / 2 + rnd.randint(-6, 6))], fill=cor, width=10)


def foto_cheia(foto):
    """Foto ocupando a tela: fundo branco (como foto de anúncio aberta no celular), produto grande."""
    tela = Image.new("RGB", (W, H), (255, 255, 255))
    if foto is None:
        return tela
    foto = foto.convert("RGB")
    esc = min(1000 / foto.width, 1150 / foto.height)
    foto = foto.resize((int(foto.width * esc), int(foto.height * esc)), Image.LANCZOS)
    tela.paste(foto, ((W - foto.width) // 2, 400 + (1150 - foto.height) // 2))
    return tela


def cena_produto(o, foto, rnd, mostrar_preco):
    img = foto_cheia(foto)
    d = ImageDraw.Draw(img)
    caixa_texto(d, nome_curto(o["titulo"]), W // 2 + rnd.randint(-30, 30), 200, tam=60, fundo=(0, 0, 0), cor=(255, 255, 255))
    if mostrar_preco:
        de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
        y = 1540
        if de and de > por:
            f = video.fonte("black", 66)
            t = "De " + bot.reais(de)
            b = d.textbbox((0, 0), t, font=f)
            x = W // 2 - (b[2] - b[0]) // 2
            d.text((x, y), t, font=f, fill=(255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
            riscar(d, (x + d.textlength("de ", font=f), y + 8, x + (b[2] - b[0]), y + 70), rnd)
            y += 100
        f = video.fonte("black", 104)
        t = "Por " + bot.reais(por)
        b = d.textbbox((0, 0), t, font=f)
        x = W // 2 - (b[2] - b[0]) // 2
        d.text((x, y), t, font=f, fill=(255, 222, 0), stroke_width=10, stroke_fill=(0, 0, 0))
        circulo_mao(d, (x, y + 10, x + (b[2] - b[0]), y + 125), rnd)
    return img


def cena_reacao(base_img, texto):
    img = base_img.copy()
    caixa_texto(ImageDraw.Draw(img), texto, W // 2, 1290, tam=70, fundo=(235, 30, 40), cor=(255, 255, 255))
    return img


def gancho(foto, texto):
    img = foto_cheia(foto).filter(ImageFilter.GaussianBlur(3))
    texto_contorno(ImageDraw.Draw(img), texto, W // 2, 780, tam=80)
    return img


def final():
    img = Image.new("RGB", (W, H), (17, 17, 17))
    d = ImageDraw.Draw(img)
    texto_contorno(d, "Os links estão\nno grupo", W // 2, 640, tam=100)
    caixa_texto(d, "Telegram: link na bio", W // 2, 1000, tam=64, fundo=(34, 158, 217), cor=(255, 255, 255))
    caixa_texto(d, "@rattechpromos", W // 2, 1180, tam=54)
    return img


def montar(planos, saida, estilos=None):
    """planos: lista de (imagem, segundos, zoom_final). Corte seco + zoom lento em cada plano."""
    with tempfile.TemporaryDirectory() as tmp:
        partes = []
        for i, (img, seg, zoom) in enumerate(planos):
            p = os.path.join(tmp, f"p{i}.png")
            img.save(p)
            frames = int(seg * FPS)
            vf = (f"scale={W*2}:{H*2},zoompan=z='1+({zoom}-1)*on/{frames}':x='iw/2-(iw/zoom/2)':"
                  f"y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},format=yuv420p")
            out = os.path.join(tmp, f"p{i}.mp4")
            subprocess.run([video.ffmpeg_exe(), "-y", "-loglevel", "error", "-loop", "1", "-i", p, "-vf", vf,
                            "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out], check=True)
            partes.append(out)
        lista = os.path.join(tmp, "lista.txt")
        open(lista, "w").write("".join(f"file '{p}'\n" for p in partes))
        total = sum(s for _, s, _ in planos)
        trilha = video.proxima_trilha(estilos)
        subprocess.run([video.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista,
                        "-stream_loop", "-1", "-i", trilha, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-af", f"atrim=0:{total:.2f},afade=t=out:st={total-1:.2f}:d=1,volume=0.85",
                        "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", saida], check=True)


def main():
    bot.carregar_env()
    estado = bot.ler_estado()
    ja_usados = set(estado.get("em_videos", []))
    ofertas = escolher(bot.ler_ofertas(), ja_usados)
    if len(ofertas) < 2:
        print("Poucas ofertas novas (que ainda não apareceram em vídeo) nas últimas 24h; sem vídeo hoje.")
        return
    rnd = random.Random(datetime.now().strftime("%Y%m%d"))
    fotos = []
    for o in ofertas:
        try:
            fotos.append(video.baixar_imagem(o["imagem_url"]))
        except Exception as e:
            print("sem foto:", o["titulo"][:40], e)
            fotos.append(None)
    planos = [(gancho(fotos[0], rnd.choice(GANCHOS)), 1.8, 1.06)]
    reacoes = rnd.sample(REACOES, len(ofertas))
    for o, foto, reac in zip(ofertas, fotos, reacoes):
        sem = cena_produto(o, foto, rnd, False)
        com = cena_produto(o, foto, rnd, True)
        planos += [(sem, 0.9, 1.08), (com, 1.6, 1.05), (cena_reacao(com, reac), 0.9, 1.03)]
    planos.append((final(), 2.2, 1.04))
    os.makedirs(os.path.join(PASTA, "midia"), exist_ok=True)
    saida = os.path.join(PASTA, "midia", "nativo.mp4")
    montar(planos, saida)
    def item(o):
        d = od.desconto(o)
        return f"🔥 {nome_curto(o['titulo'])}: {bot.reais(bot.numero(o['preco_por']))}" + (f" ({d}% OFF)" if d else "")
    itens = "\n".join(item(o) for o in ofertas)
    lojas = sorted({(bot.loja_de(o.get("link_afiliado")) or ("", "Mercado Livre"))[1].lower() for o in ofertas})
    onde = " e ".join(lojas) if len(lojas) <= 2 else ", ".join(lojas[:-1]) + " e " + lojas[-1]
    legenda = (f"Achados de hoje no {onde.title()} 👇\n\n{itens}\n\n"
               "📲 Os links estão no grupo do Telegram e no canal do WhatsApp (links na bio).\n"
               "Os preços podem mudar a qualquer momento. Links de afiliado.\n\n"
               "#rattechpromos #ofertas #achadinhos #promoção #setupgamer #pcgamer " +
               " ".join("#" + l.replace(" ", "").replace("!", "") for l in lojas))
    open(os.path.join(PASTA, "midia", "nativo_legenda.txt"), "w", encoding="utf-8").write(legenda)
    print(legenda)
    usados = estado.get("em_videos", []) + [o.get("link_afiliado") for o in ofertas]
    estado["em_videos"] = usados[-400:]
    bot.salvar_estado(estado)
    video.guardar_no_repo(["midia/nativo.mp4", "midia/nativo_legenda.txt", "estado.json", "midia/trilhas/ultimas.txt"], "vídeo das ofertas de hoje")
    dono = os.environ.get("TELEGRAM_DONO") or bot.ler_estado().get("dono")
    if dono:
        import publicar
        publicar.enviar_video_telegram(saida, "Vídeo no estilo novo (exemplo)\n\n" + legenda, dono)


if __name__ == "__main__":
    main()
