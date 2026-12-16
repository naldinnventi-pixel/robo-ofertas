"""Escolhe, entre as fotos do próprio anúncio do Mercado Livre, uma com cenário (sem fundo branco).

Os vendedores costumam colocar fotos "de verdade" (produto na mão, na caixa, no ambiente) no meio da galeria.
melhor_foto(oferta) -> URL da foto escolhida, ou None (aí usa a foto normal).
"""
import io, re, subprocess, sys, urllib.request

try:
    from PIL import Image
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=False)
    from PIL import Image

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36", "Accept-Language": "pt-BR,pt;q=0.9"}


def _abrir(url, limite=3_000_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
        return r.read(limite)


def galeria(link):
    pagina = _abrir(link).decode("utf-8", "ignore")
    ids = []
    bloco = re.search(r'"pictures"\s*:\s*\[(.*?)\]', pagina, re.S)
    fonte = bloco.group(1) if bloco else pagina
    for i in re.findall(r'(\d{5,7}-ML[A-Z]{1,2}\d+_\d{6})', fonte):
        if i not in ids:
            ids.append(i)
    return [f"https://http2.mlstatic.com/D_NQ_NP_{i}-O.jpg" for i in ids[:10]]


def fundo_branco(img):
    img = img.convert("RGB").resize((120, 120))
    borda = [img.getpixel((x, y)) for x in range(120) for y in (0, 1, 118, 119)] + \
            [img.getpixel((x, y)) for y in range(120) for x in (0, 1, 118, 119)]
    return sum(1 for p in borda if min(p) > 232) / len(borda) > 0.45


def melhor_foto(oferta):
    link = (oferta.get("link_afiliado") or "").strip()
    if not link.startswith("http"):
        return None
    for url in galeria(link)[1:]:  # a 1ª é a de fundo branco de sempre
        try:
            img = Image.open(io.BytesIO(_abrir(url)))
        except Exception:
            continue
        if min(img.size) < 400:
            continue
        if not fundo_branco(img):
            return url
    return None
