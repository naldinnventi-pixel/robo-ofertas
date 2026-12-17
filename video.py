"""
Gerador de vídeos verticais (1080x1920, formato Reels/TikTok) sem precisar saber editar vídeo.

Cada vídeo é uma sequência de "cenas" (imagens desenhadas com Pillow) unidas com transição
suave pelo ffmpeg. Usado por rattech_diario.py e ofertas_diario.py.
"""

import io
import os
import shutil
import subprocess
import tempfile
import urllib.request

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
PASTA = os.path.dirname(os.path.abspath(__file__))
FONTES = os.path.join(PASTA, "midia", "fontes")


def ffmpeg_exe():
    """Usa o ffmpeg do sistema; se não tiver, usa o que vem no pacote imageio-ffmpeg."""
    achado = shutil.which("ffmpeg")
    if achado:
        return achado
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def fonte(peso, tamanho):
    nomes = {"black": "Inter-Black.otf", "extra": "Inter-ExtraBold.otf", "bold": "Inter-Bold.otf",
             "semi": "Inter-SemiBold.otf", "medium": "Inter-Medium.otf"}
    return ImageFont.truetype(os.path.join(FONTES, nomes[peso]), tamanho)


def cor(hexa, alfa=255):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4)) + (alfa,)


def quebrar(draw, texto, fnt, largura_max, max_linhas=None):
    """Quebra o texto em linhas que cabem na largura. Corta com … se passar do limite."""
    palavras, linhas, atual = texto.split(), [], ""
    for p in palavras:
        teste = (atual + " " + p).strip()
        if draw.textlength(teste, font=fnt) <= largura_max:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    if max_linhas and len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        while linhas[-1] and draw.textlength(linhas[-1] + "…", font=fnt) > largura_max:
            linhas[-1] = linhas[-1][:-1]
        linhas[-1] = linhas[-1].rstrip() + "…"
    return linhas


def texto_bloco(draw, linhas, fnt, x, y, cor_txt, entre=1.18, centro=False):
    """Escreve várias linhas; devolve o y logo abaixo do bloco."""
    altura = int(fnt.size * entre)
    for linha in linhas:
        lx = x - draw.textlength(linha, font=fnt) / 2 if centro else x
        draw.text((lx, y), linha, font=fnt, fill=cor_txt)
        y += altura
    return y


def tela(fundo):
    img = Image.new("RGBA", (W, H), cor(fundo))
    return img, ImageDraw.Draw(img)


def baixar_imagem(url):
    """Baixa a foto do produto. Devolve None se falhar."""
    if not url or not url.startswith("http"):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return Image.open(io.BytesIO(r.read())).convert("RGBA")
    except Exception as e:
        print("Foto não baixou:", e)
        return None


def colar_contido(base, foto, caixa):
    """Cola a foto inteira dentro da caixa (x0, y0, x1, y1), sem cortar, centralizada."""
    x0, y0, x1, y1 = caixa
    foto = foto.copy()
    foto.thumbnail((x1 - x0, y1 - y0), Image.LANCZOS)
    base.alpha_composite(foto, (x0 + (x1 - x0 - foto.width) // 2, y0 + (y1 - y0 - foto.height) // 2))


def montar_video(cenas, saida, segundos_por_cena=3.2, transicao=0.45):
    """
    cenas: lista de imagens PIL (1080x1920). Gera um MP4 H.264 com transição entre as cenas
    e a trilha própria (midia/trilha.m4a). No TikTok você ainda pode trocar por uma música em alta.
    """
    with tempfile.TemporaryDirectory() as tmp:
        arquivos = []
        for i, c in enumerate(cenas):
            caminho = os.path.join(tmp, f"c{i:02d}.png")
            c.convert("RGB").save(caminho)
            arquivos.append(caminho)

        n = len(arquivos)
        entradas = []
        for a in arquivos:
            entradas += ["-loop", "1", "-t", f"{segundos_por_cena}", "-framerate", "30", "-i", a]
        total = n * segundos_por_cena - (n - 1) * transicao
        trilha = proxima_trilha(["lofi", "synthwave", "house", "eletro"])
        if os.path.exists(trilha):  # trilha própria, sem direitos autorais, em loop
            entradas += ["-stream_loop", "-1", "-i", trilha]
        else:
            entradas += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]

        filtros, anterior = [], "[0:v]"
        for i in range(1, n):
            deslocamento = i * (segundos_por_cena - transicao)
            saida_lbl = f"[v{i}]"
            filtros.append(f"{anterior}[{i}:v]xfade=transition=slideup:duration={transicao}:"
                           f"offset={deslocamento:.2f}{saida_lbl}")
            anterior = saida_lbl
        filtros.append(f"{anterior}format=yuv420p[vout]")
        filtros.append(f"[{n}:a]atrim=0:{total:.2f},afade=t=in:d=0.3,"
                       f"afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2,volume=0.85[aout]")

        cmd = [ffmpeg_exe(), "-y", "-loglevel", "warning", *entradas,
               "-filter_complex", ";".join(filtros),
               "-map", "[vout]", "-map", "[aout]",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", "30",
               "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", saida]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:  # o ffmpeg às vezes cai (código -11) no runner: tenta de novo, depois sem transição
            print("ffmpeg falhou (", r.returncode, "), tentando de novo")
            r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            simples = [f"[{i}:v]" for i in range(n)]
            filtros2 = [f"{''.join(simples)}concat=n={n}:v=1:a=0,format=yuv420p[vout]", filtros[-1].replace(
                f"atrim=0:{total:.2f}", f"atrim=0:{n * segundos_por_cena:.2f}")]
            cmd2 = cmd[:cmd.index("-filter_complex") + 1] + [";".join(filtros2)] + cmd[cmd.index("-filter_complex") + 2:]
            cmd2[cmd2.index("-preset") + 1] = "ultrafast"
            print("usando versão sem transição")
            r = subprocess.run(cmd2, capture_output=True, text=True)
        if r.returncode != 0:
            print("ffmpeg falhou, código", r.returncode, "\n", r.stderr[-3000:], r.stdout[-1000:])
            r.check_returncode()
    return saida


def guardar_no_repo(arquivos, msg):
    """Salva os arquivos no repositório (pra publicação automática pelo computador do dono). Falha sem travar."""
    import shutil
    try:
        subprocess.run(["git", "config", "user.name", "robo-ofertas"], check=False)
        subprocess.run(["git", "config", "user.email", "robo@users.noreply.github.com"], check=False)
        subprocess.run(["git", "add", "-f", *arquivos], check=True)
        subprocess.run(["git", "commit", "-q", "-m", msg], check=False)
        subprocess.run(["git", "pull", "--rebase", "--autostash", "-q"], check=False)
        subprocess.run(["git", "push", "-q"], check=False)
    except Exception as e:
        print("Não salvei no repositório:", e)


def proxima_trilha(estilos=None):
    """Escolhe a próxima trilha da pasta midia/trilhas, sem repetir as últimas usadas.
    O histórico fica em midia/trilhas/ultimas.txt (salvo junto com os vídeos)."""
    import random
    pasta = os.path.join(PASTA, "midia", "trilhas")
    todas = sorted(f[:-4] for f in os.listdir(pasta) if f.endswith(".m4a")) if os.path.isdir(pasta) else []
    if estilos:
        todas = [t for t in todas if t in estilos] or todas
    if not todas:
        return os.path.join(PASTA, "midia", "trilha.m4a")
    hist_arq = os.path.join(pasta, "ultimas.txt")
    hist = open(hist_arq).read().split() if os.path.exists(hist_arq) else []
    livres = [t for t in todas if t not in hist[-(len(todas) - 1):]] or todas
    escolha = random.choice(livres)
    open(hist_arq, "w").write(" ".join((hist + [escolha])[-20:]))
    print("trilha:", escolha)
    return os.path.join(pasta, escolha + ".m4a")
