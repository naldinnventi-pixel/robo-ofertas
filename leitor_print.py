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
    de = por = None
    # 1) as linhas de parcelamento são as mais confiáveis (o OCR erra os centavos pequenos do preço grande)
    for l in linhas:
        b = l.lower()
        m = re.search(r"total parcelado\s*R\s?\$\s*([\d.]+,\d{2})", l, re.I)
        if m:
            por = _valor(m.group(1))
            break
        m = re.search(r"(\d{1,2})\s?x\s*(?:de\s*)?R\s?\$\s*([\d.]+,\d{2})\s*sem juros", l, re.I)
        if m and por is None:
            por = int(m.group(1)) * _valor(m.group(2))
    for l in linhas:
        b = l.lower()
        vals = [v for v in (_valor(x) for x in RE_VALOR.findall(l)) if v > 0]
        if not vals:
            continue
        if re.search(r"\b(de|era|antes|anterior|recomendado|pre[çc]o de lista)\b", b) and de is None \
                and not re.search(r"(\d+\s?x|parcel)", b):
            de = vals[0]
        elif por is None and not re.search(r"(parcel|\d+\s?x|em até|frete|economi|cupom)", b) and "," in l:
            por = vals[0]
    todos = [v for v in (_valor(x) for x in RE_VALOR.findall(texto)) if v > 0]
    if por is None and todos:
        por = min(todos)
    if de is None and por:
        maiores = [v for v in todos if v > por * 1.05 and v < por * 5]
        if maiores:
            de = max(maiores)
    if por:
        dados["preco_por"] = f"{por:.2f}".replace(".", ",")
    if de and por and de > por:
        dados["preco_de"] = f"{de:.2f}".replace(".", ",")
    # 2) nome: a linha mais "de produto" (comprida, com letras, sem preço e sem cara de menu)
    lixo = re.compile(r"(R\s?\$|frete|entrega|compre|carrinho|parcel|avalia|vendido|estoque|cupom|\d+%|"
                      r"amazon|shopee|kabum|buscar|pesquisar|ofertas|prime|in[íi]cio|conta|menu|hist[óo]rico)", re.I)
    candidatos = []
    for l in linhas:
        l2 = re.sub(r"^(edi[çc][ãa]o|cor|tamanho|estilo|modelo|vers[ãa]o)\s*:\s*", "", l, flags=re.I)
        if len(l2) >= 15 and sum(c.isalpha() for c in l2) > len(l2) * 0.5 and not lixo.search(l2):
            palavras = l2.split()
            inicio = " ".join(palavras[:3])
            segunda = l2.find(inicio, len(inicio))
            if len(palavras) >= 6 and segunda > 0:  # duas colunas grudadas pelo OCR: fica com a primeira
                l2 = l2[:segunda].strip()
            candidatos.append((l2, l2 != l))  # (texto, veio de "Edição:/Modelo:" -> mais confiável)
    def nota(l):  # quantas palavras "de verdade" a linha tem (o OCR inventa lixo nas fotos)
        boas = [p for p in l.split() if len(p) >= 3 and sum(c.isalpha() for c in p) >= len(p) - 1]
        return len(boas) - 2 * len(re.findall(r"[|:;“”\"'_=]", l))
    if candidatos:
        melhor, _ = max(candidatos, key=lambda c: nota(c[0]) + (3 if c[1] else 0))
        if nota(melhor) >= 3:
            dados["titulo"] = re.sub(r"\s+", " ", melhor)[:110]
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
