"""Lê o print da tela de um produto (Amazon, Shopee, KaBuM!...) e tira nome, preço antigo e preço novo.

Usa OCR (tesseract, em português). Instala sozinho no GitHub na primeira vez que precisar.
ler(file_id) -> {"titulo": ..., "preco_de": ..., "preco_por": ...} (só o que conseguir achar)
"""
import io, json, os, re, shutil, subprocess, sys, urllib.request

RE_VALOR = re.compile(r"R\s?\$\s*([\d.]{1,9}(?:,\d{2})?)")


def _instalar():
    if shutil.which("tesseract"):
        return True
    print("Instalando o leitor de prints (tesseract)...")
    r = subprocess.run("sudo apt-get install -y -qq tesseract-ocr tesseract-ocr-por >/dev/null 2>&1 || "
                       "(sudo apt-get update -qq >/dev/null && sudo apt-get install -y -qq tesseract-ocr "
                       "tesseract-ocr-por >/dev/null)", shell=True)
    return r.returncode == 0 and bool(shutil.which("tesseract"))


def _baixar(file_id):
    tok = os.environ["TELEGRAM_TOKEN"]
    info = json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/getFile?file_id={file_id}", timeout=30))
    return urllib.request.urlopen(f"https://api.telegram.org/file/bot{tok}/{info['result']['file_path']}", timeout=30).read()


def _valor(txt):
    try:
        return float(txt.replace(".", "").replace(",", "."))
    except ValueError:
        return 0.0


def interpretar(texto):
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    dados = {}
    # preço antigo: linha com "De", "era", "antes" ou "Preço anterior"/"recomendado"
    de = por = None
    for l in linhas:
        b = l.lower()
        vals = [_valor(v) for v in RE_VALOR.findall(l)]
        vals = [v for v in vals if v > 0]
        if not vals:
            continue
        if re.search(r"\b(de|era|antes|anterior|recomendado|pre[çc]o de lista|de:)\b", b) and de is None:
            de = vals[0]
        elif por is None and not re.search(r"(parcela|\d+\s?x|em até|frete|economi|cupom)", b):
            por = vals[0]
    todos = [v for v in (_valor(x) for x in RE_VALOR.findall(texto)) if v > 0]
    if por is None and todos:
        por = min(todos)
    if de is None and len(set(todos)) >= 2:
        maior = max(todos)
        if por and maior > por * 1.05:
            de = maior
    if por:
        dados["preco_por"] = f"{por:.2f}".replace(".", ",")
    if de and por and de > por:
        dados["preco_de"] = f"{de:.2f}".replace(".", ",")
    # nome: a linha mais "de produto" (comprida, com letras, sem preço e sem cara de menu)
    lixo = re.compile(r"(R\s?\$|frete|entrega|compre|carrinho|parcel|avalia|vendido|estoque|cupom|\d+%|"
                      r"amazon|shopee|kabum|buscar|pesquisar|ofertas|prime)", re.I)
    candidatos = [l for l in linhas if len(l) >= 18 and sum(c.isalpha() for c in l) > len(l) * 0.5 and not lixo.search(l)]
    if candidatos:
        i = linhas.index(candidatos[0])
        titulo = candidatos[0]
        if i + 1 < len(linhas) and linhas[i + 1] in candidatos and len(titulo) < 60:  # nome em 2 linhas
            titulo += " " + linhas[i + 1]
        dados["titulo"] = re.sub(r"\s+", " ", titulo)[:110]
    return dados


def ler(file_id):
    if not _instalar():
        print("Não consegui instalar o leitor de prints.")
        return {}
    from PIL import Image, ImageOps
    img = Image.open(io.BytesIO(_baixar(file_id))).convert("L")
    if img.width < 1400:  # aumenta para o OCR ler melhor
        img = img.resize((img.width * 2, img.height * 2))
    caminho = "/tmp/print_ocr.png"
    ImageOps.autocontrast(img).save(caminho)
    r = subprocess.run(["tesseract", caminho, "-", "-l", "por", "--psm", "4"], capture_output=True, text=True)
    texto = r.stdout
    print("OCR do print:", texto.replace("\n", " | ")[:400])
    return interpretar(texto)


if __name__ == "__main__":
    print(interpretar(open(sys.argv[1]).read()))
