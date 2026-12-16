"""Monta a arte das ofertas: tira o fundo branco da foto do produto e coloca num cenário chamativo.

vitrine(oferta) -> bytes JPEG 1080x1080 (ou None se não der).
"""
import io, os, random, subprocess, sys, urllib.request, json

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops
except ImportError:  # o workflow de postagem não instala o Pillow; instala aqui na hora
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=False)
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops

PASTA = os.path.dirname(os.path.abspath(__file__))
FONTES = os.path.join(PASTA, "midia", "fontes")
L = 1080

# cenário por tópico: (cor do fundo escuro, cor do brilho, cor de destaque, rótulo)
TEMAS = {
    "placas":       ("#07120A", "#22C55E", "#4ADE80", "PLACA DE VÍDEO"),
    "processadores":("#0F0A1E", "#8B5CF6", "#A78BFA", "PROCESSADOR"),
    "placamae":     ("#06121A", "#0EA5E9", "#38BDF8", "PLACA-MÃE"),
    "memoria":      ("#140A1A", "#D946EF", "#F0ABFC", "MEMÓRIA RAM"),
    "armazenamento":("#0A1020", "#3B82F6", "#93C5FD", "ARMAZENAMENTO"),
    "fontes":       ("#1A1205", "#F59E0B", "#FCD34D", "FONTE"),
    "perifericos":  ("#14061A", "#EC4899", "#22D3EE", "PERIFÉRICO GAMER"),
    "monitores":    ("#050B18", "#2563EB", "#22D3EE", "MONITOR"),
    "consoles":     ("#060A1A", "#1D4ED8", "#60A5FA", "CONSOLE"),
    "setup":        ("#120618", "#A855F7", "#22D3EE", "SETUP"),
    "notebooks":    ("#0B1220", "#0891B2", "#22D3EE", "NOTEBOOK"),
    "eletronicos":  ("#0B1220", "#06B6D4", "#67E8F9", "ELETRÔNICOS"),
    "casa":         ("#1A0E07", "#F97316", "#FDBA74", "CASA E COZINHA"),
    "moda":         ("#1A0710", "#F43F5E", "#FDA4AF", "MODA E ESTILO"),
    "geral":        ("#0B1220", "#22D3EE", "#22D3EE", "ACHADO DO DIA"),
}


def fonte(peso, tam):
    return ImageFont.truetype(os.path.join(FONTES, f"Inter-{peso}.otf"), tam)


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def baixar(foto):
    """Aceita URL ou file_id do Telegram."""
    if not foto.startswith("http"):
        tok = os.environ["TELEGRAM_TOKEN"]
        r = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getFile?file_id={foto}", timeout=30))
        foto = f"https://api.telegram.org/file/bot{tok}/{r['result']['file_path']}"
    req = urllib.request.Request(foto, headers={"User-Agent": "Mozilla/5.0"})
    return Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=30).read())).convert("RGB")


def recortar(img):
    """Remove o fundo claro ligado às bordas. Devolve RGBA ou None se a foto não tiver fundo branco."""
    img = img.copy()
    w, h = img.size
    borda = [img.getpixel((x, y)) for x in range(0, w, max(1, w // 40)) for y in (0, h - 1)] + \
            [img.getpixel((x, y)) for y in range(0, h, max(1, h // 40)) for x in (0, w - 1)]
    claros = sum(1 for p in borda if min(p) > 225)
    if claros < len(borda) * 0.7:
        return None  # foto já tem cenário: não mexe
    marca = (255, 0, 255)
    pontos = [(x, y) for x in range(0, w, 8) for y in (0, h - 1)] + [(x, y) for y in range(0, h, 8) for x in (0, w - 1)]
    for p in pontos:
        if min(img.getpixel(p)) > 240 and img.getpixel(p) != marca:
            ImageDraw.floodfill(img, p, marca, thresh=12)
    r, g, b = img.split()
    fundo = ImageChops.multiply(
        r.point(lambda v: 255 if v == 255 else 0),
        ImageChops.multiply(g.point(lambda v: 255 if v == 0 else 0), b.point(lambda v: 255 if v == 255 else 0)))
    alfa = ImageChops.invert(fundo).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    orig = img.copy()
    rgba = orig.convert("RGBA")
    rgba.putalpha(alfa)
    caixa = alfa.point(lambda v: 255 if v > 40 else 0).getbbox()
    if not caixa:
        return None
    rec = rgba.crop(caixa)
    if rec.width * rec.height < w * h * 0.03:
        return None
    return rec


def fundo_cenario(tema, semente):
    escuro, brilho, destaque, _ = TEMAS.get(tema, TEMAS["geral"])
    rnd = random.Random(semente)
    base = Image.new("RGB", (L, L), hexrgb(escuro))
    # brilho grande atrás do produto
    luz = Image.new("L", (L, L), 0)
    d = ImageDraw.Draw(luz)
    cx, cy = L // 2 + rnd.randint(-60, 60), 500
    d.ellipse((cx - 380, cy - 380, cx + 380, cy + 380), fill=200)
    luz = luz.filter(ImageFilter.GaussianBlur(150))
    base = Image.composite(Image.new("RGB", (L, L), hexrgb(brilho)), base, luz)
    # raios diagonais de "vitrine"
    raios = Image.new("L", (L, L), 0)
    d = ImageDraw.Draw(raios)
    for i in range(rnd.randint(4, 7)):
        x = rnd.randint(-200, L)
        larg = rnd.randint(30, 110)
        d.polygon([(x, 0), (x + larg, 0), (x + larg + 500, L), (x + 500, L)], fill=rnd.randint(18, 40))
    raios = raios.filter(ImageFilter.GaussianBlur(18))
    base = Image.composite(Image.new("RGB", (L, L), (255, 255, 255)), base, raios)
    # palco: elipse clara no chão
    palco = Image.new("L", (L, L), 0)
    ImageDraw.Draw(palco).ellipse((170, 770, 910, 900), fill=120)
    palco = palco.filter(ImageFilter.GaussianBlur(25))
    base = Image.composite(Image.new("RGB", (L, L), hexrgb(destaque)), base, palco)
    # pontinhos de brilho
    d = ImageDraw.Draw(base)
    for _ in range(40):
        x, y, r = rnd.randint(0, L), rnd.randint(0, 760), rnd.choice([1, 2, 2, 3])
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))
    return base, hexrgb(destaque)


def selo(d, x, y, texto, cor_fundo, cor_texto, tam=58, raio=26, pad=(28, 14)):
    f = fonte("Black", tam)
    bx = d.textbbox((0, 0), texto, font=f)
    w, h = bx[2] - bx[0] + pad[0] * 2, bx[3] - bx[1] + pad[1] * 2
    d.rounded_rectangle((x, y, x + w, y + h), raio, fill=cor_fundo)
    d.text((x + pad[0] - bx[0], y + pad[1] - bx[1]), texto, font=f, fill=cor_texto)
    return w, h


def num(v):
    try:
        return float(str(v).replace("R$", "").replace(".", "").replace(",", ".").strip())
    except ValueError:
        return 0.0


def brl(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def vitrine(oferta, tema=None):
    foto = (oferta.get("imagem_url") or "").strip()
    if not foto:
        return None
    prod = recortar(baixar(foto))
    if prod is None:
        return None
    tema = tema or oferta.get("categoria") or "geral"
    base, destaque = fundo_cenario(tema, oferta.get("titulo", ""))
    # produto grande, centralizado, com sombra e reflexo
    maxw, maxh = 760, 600
    esc = min(maxw / prod.width, maxh / prod.height)
    prod = prod.resize((int(prod.width * esc), int(prod.height * esc)), Image.LANCZOS)
    px, py = (L - prod.width) // 2, 830 - prod.height
    sombra = Image.new("L", (L, L), 0)
    ImageDraw.Draw(sombra).ellipse((L // 2 - prod.width // 2 + 40, 805, L // 2 + prod.width // 2 - 40, 860), fill=170)
    sombra = sombra.filter(ImageFilter.GaussianBlur(22))
    base = Image.composite(Image.new("RGB", (L, L), (0, 0, 0)), base, sombra)
    m = 60
    alfa = Image.new("L", (prod.width + 2 * m, prod.height + 2 * m), 0)
    alfa.paste(prod.split()[3], (m, m))
    contorno = alfa.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(16))
    brilho = Image.new("RGBA", alfa.size, destaque + (0,))
    brilho.putalpha(contorno.point(lambda v: int(v * 0.8)))
    base = base.convert("RGBA")
    base.alpha_composite(brilho, (px - m, py - m))
    base.alpha_composite(prod, (px, py))
    d = ImageDraw.Draw(base)
    # topo: marca + rótulo da categoria
    rotulo = TEMAS.get(tema, TEMAS["geral"])[3]
    d.text((56, 52), "RATTECH", font=fonte("Black", 34), fill=(255, 255, 255))
    d.text((56 + d.textlength("RATTECH ", font=fonte("Black", 34)), 52), "PROMOS", font=fonte("Black", 34), fill=destaque)
    fr = fonte("Bold", 26)
    w = d.textlength(rotulo, font=fr)
    d.rounded_rectangle((L - 56 - w - 36, 48, L - 56, 92), 22, outline=destaque, width=3)
    d.text((L - 56 - w - 18, 54), rotulo, font=fr, fill=(255, 255, 255))
    # selo de desconto inclinado
    de, por = num(oferta.get("preco_de")), num(oferta.get("preco_por"))
    if de > por > 0:
        pct = round((1 - por / de) * 100)
        s = Image.new("RGBA", (400, 200), (0, 0, 0, 0))
        sw, sh = selo(ImageDraw.Draw(s), 10, 10, f"-{pct}%", (255, 214, 0), (12, 12, 12), tam=72, raio=30)
        s = s.crop((0, 0, sw + 20, sh + 20)).rotate(8, expand=True, resample=Image.BICUBIC)
        base.alpha_composite(s, (L - s.width - 40, 130))
    # faixa de preço embaixo
    if por > 0:
        d = ImageDraw.Draw(base)
        y = 905
        if de > por:
            ft = fonte("SemiBold", 36)
            t = brl(de)
            d.text((60, y + 30), t, font=ft, fill=(200, 205, 215))
            tw = d.textlength(t, font=ft)
            d.line((58, y + 52, 62 + tw, y + 52), fill=(244, 63, 94), width=5)
        fp = fonte("Black", 84)
        t = brl(por)
        tw = d.textlength(t, font=fp)
        d.rounded_rectangle((L - 60 - tw - 44, y, L - 60, y + 120), 28, fill=destaque)
        d.text((L - 60 - tw - 22, y + 12), t, font=fp, fill=(10, 14, 24))
    saida = io.BytesIO()
    base.convert("RGB").save(saida, "JPEG", quality=90)
    return saida.getvalue()


if __name__ == "__main__":  # teste: python arte.py arquivo.jpg categoria
    img = Image.open(sys.argv[1]).convert("RGB")
    globals()["baixar"] = lambda f: img
    open("teste_arte.jpg", "wb").write(vitrine({"imagem_url": "x", "titulo": "Teste", "preco_de": "1399", "preco_por": "531,92"},
                                               sys.argv[2] if len(sys.argv) > 2 else "monitores"))
