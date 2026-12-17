"""Gera várias trilhas instrumentais próprias (sem direitos autorais), cada uma num estilo,
para os vídeos não repetirem sempre a mesma música. Saída: midia/trilhas/<estilo>.m4a

Estilos: phonk, funk, trap, chiptune, synthwave, house, lofi, eletro
python midia/gerar_trilhas.py
"""
import os, subprocess, sys, wave
import numpy as np

SR = 44100
PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trilhas")
RNG = np.random.default_rng(7)


def nota(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, ataque=0.005, decai=6.0):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(ataque, 1e-4)) * np.exp(-t * decai)


def osc(tipo, f, n, fase=0.0):
    t = np.arange(n) / SR
    x = (f * t + fase) % 1.0
    if tipo == "sin":
        return np.sin(2 * np.pi * f * t)
    if tipo == "sq":
        return np.where(x < 0.5, 1.0, -1.0)
    if tipo == "saw":
        return 2 * x - 1
    if tipo == "tri":
        return 2 * np.abs(2 * x - 1) - 1
    raise ValueError(tipo)


def add(mix, ini, sinal):
    i = int(ini * SR)
    if i >= len(mix):
        return
    fim = min(len(mix), i + len(sinal))
    mix[i:fim] += sinal[:fim - i]


def kick(n=0.35, grave=50, punch=110, vol=0.9):
    m = int(n * SR); t = np.arange(m) / SR
    f = grave + punch * np.exp(-t * 35)
    return vol * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def k808(f, n=0.8, vol=0.7):
    m = int(n * SR); t = np.arange(m) / SR
    fr = f * (1 + 1.5 * np.exp(-t * 40))
    s = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t * 2.5)
    return vol * np.tanh(2.2 * s)


def ruido(n, decai, vol, cor=0.0):
    m = int(n * SR)
    r = RNG.standard_normal(m)
    if cor:
        r = np.convolve(r, np.ones(int(cor)) / cor, mode="same")
    return vol * r * env(m, 0.001, decai)


def clap(vol=0.35):
    s = ruido(0.18, 22, vol)
    return s - np.convolve(s, np.ones(8) / 8, mode="same")  # tira o grave


def hat(vol=0.12, aberto=False):
    s = ruido(0.25 if aberto else 0.05, 12 if aberto else 70, vol)
    return s - np.convolve(s, np.ones(4) / 4, mode="same")


def cowbell(f, n=0.25, vol=0.22):
    m = int(n * SR)
    s = osc("sq", f, m) * 0.6 + osc("sq", f * 1.48, m) * 0.4
    return vol * s * env(m, 0.002, 9)


def pad(notas, n, tipo="saw", vol=0.05, decai=0.4):
    m = int(n * SR)
    s = sum(osc(tipo, nota(x), m) + osc(tipo, nota(x) * 1.004, m) for x in notas)
    s = np.convolve(s, np.ones(6) / 6, mode="same")  # filtro simples
    return vol * s * env(m, 0.08, decai)


def lead(m_nota, n, tipo="sq", vol=0.08, decai=5.0):
    m = int(n * SR)
    return vol * osc(tipo, nota(m_nota), m) * env(m, 0.004, decai)


def nova(bpm, compassos=8):
    beat = 60 / bpm
    return np.zeros(int(SR * beat * 4 * compassos) + SR), beat


# ---------------------------------------------------------------- estilos
def phonk():
    mix, b = nova(130)
    progs = [[50, 53, 57], [46, 50, 53], [48, 52, 55], [45, 49, 52]]  # Dm Bb C A
    melodia = [74, 74, 72, 74, 77, 74, 72, 69, 70, 70, 69, 70, 72, 70, 69, 65]
    for c in range(8):
        base = c * 4 * b
        raiz = progs[c % 4][0]
        for i, s in enumerate([0, 1.5, 2.5, 3]):
            add(mix, base + s * b, k808(nota(raiz - 24), 0.6))
        for s in (1, 3):
            add(mix, base + s * b, clap(0.4))
        for h in range(8):
            add(mix, base + h * b / 2, hat(0.09))
        for i in range(16):  # cowbell característico do phonk
            if i % 2 == 0 or i in (5, 11):
                add(mix, base + i * b / 4, cowbell(nota(melodia[(i + c * 3) % 16] - 12)))
    return mix


def funk():
    mix, b = nova(130)
    # tamborzão: kick e caixa no padrão clássico do funk carioca
    padrao_k = [0, 0.75, 1.5, 2, 2.75, 3.5]
    for c in range(8):
        base = c * 4 * b
        for s in padrao_k:
            add(mix, base + s * b, kick(0.3, 48, 140))
        for s in (1, 2.5, 3):
            add(mix, base + s * b, clap(0.38))
        for h in range(16):
            add(mix, base + h * b / 4, hat(0.05 if h % 2 else 0.08))
        if c % 2 == 1:
            for i, m in enumerate([67, 70, 72, 70]):  # "tchu tcha" de synth
                add(mix, base + (i * 0.5 + 2) * b, lead(m, b * 0.4, "saw", 0.06, 8))
        add(mix, base, pad([55, 58, 62], 4 * b, "saw", 0.025, 0.6))
    return mix


def trap():
    mix, b = nova(140)
    progs = [[57, 60, 64], [53, 57, 60], [55, 58, 62], [52, 55, 59]]
    for c in range(8):
        base = c * 4 * b
        add(mix, base, pad(progs[c % 4], 4 * b, "tri", 0.05, 0.3))
        add(mix, base, k808(nota(progs[c % 4][0] - 24), 1.4))
        add(mix, base + 2.5 * b, k808(nota(progs[c % 4][0] - 24), 0.7))
        add(mix, base + 2 * b, clap(0.42))
        passos = 16 if c % 2 == 0 else 24  # rolls de chimbal
        for h in range(passos):
            add(mix, base + h * 4 * b / passos, hat(0.07))
        for i, m in enumerate([76, 79, 81, 79]):
            add(mix, base + i * b, lead(m, b * 0.9, "sin", 0.05, 3))
    return mix


def chiptune():
    mix, b = nova(150)
    progs = [[60, 64, 67], [57, 60, 64], [53, 57, 60], [55, 59, 62]]
    mel = [72, 76, 79, 84, 83, 79, 76, 74, 72, 74, 76, 79, 77, 76, 74, 71]
    for c in range(8):
        base = c * 4 * b
        ac = progs[c % 4]
        for i in range(16):
            add(mix, base + i * b / 4, lead(ac[i % 3] + 12, b / 4, "sq", 0.035, 10))  # arpejo 8-bit
        for i in range(8):
            add(mix, base + i * b / 2, lead(mel[(i + c * 8) % 16], b / 2, "sq", 0.06, 3))
        for i in range(4):
            add(mix, base + i * b, lead(ac[0] - 24, b * 0.8, "tri", 0.12, 2))
            add(mix, base + i * b, ruido(0.06, 60, 0.12) if i % 2 else kick(0.15, 60, 200, 0.5))
    return mix


def synthwave():
    mix, b = nova(100)
    progs = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]
    for c in range(8):
        base = c * 4 * b
        ac = progs[c % 4]
        add(mix, base, pad(ac + [ac[0] + 12], 4 * b, "saw", 0.035, 0.2))
        for i in range(16):
            add(mix, base + i * b / 4, lead(ac[0] - 12, b / 4, "saw", 0.07, 9))  # baixo em semicolcheias
        for i in range(4):
            add(mix, base + i * b, kick(0.3))
            if i % 2:
                add(mix, base + i * b, ruido(0.3, 9, 0.25, 3))  # caixa gorda
        for i, m in enumerate([76, 74, 72, 74, 76, 79, 76, 74]):
            if c >= 4:
                add(mix, base + i * b / 2, lead(m, b / 2, "saw", 0.04, 2))
    return mix


def house():
    mix, b = nova(124)
    progs = [[57, 60, 64, 67], [55, 59, 62, 66], [53, 57, 60, 64], [52, 55, 59, 62]]
    for c in range(8):
        base = c * 4 * b
        ac = progs[c % 4]
        for i in range(4):
            add(mix, base + i * b, kick(0.25, 50, 90))
            add(mix, base + (i + 0.5) * b, hat(0.1, aberto=True))
            add(mix, base + (i + 0.5) * b, lead(ac[0] - 24, b * 0.4, "saw", 0.1, 7))
            add(mix, base + (i + 0.75) * b, pad(ac, b * 0.3, "saw", 0.03, 6))  # stab de piano/órgão
        for i in (1, 3):
            add(mix, base + i * b, clap(0.3))
    return mix


def lofi():
    mix, b = nova(82)
    progs = [[62, 65, 69, 72], [55, 59, 62, 65], [60, 64, 67, 71], [57, 60, 64, 67]]  # Dm9 G7 Cmaj7 Am7
    for c in range(8):
        base = c * 4 * b
        ac = progs[c % 4]
        for j, n in enumerate(ac):  # acorde "dedilhado" de piano elétrico
            add(mix, base + j * 0.03, lead(n, 3.8 * b, "tri", 0.05, 0.9))
        for s in (0, 1.75, 2.5):
            add(mix, base + s * b, kick(0.25, 48, 60, 0.6))
        for s in (1, 3):
            add(mix, base + s * b, ruido(0.2, 18, 0.15, 6))
        for h in range(8):
            sw = 0.06 if h % 2 else 0  # swing
            add(mix, base + (h / 2 + sw) * b, hat(0.04))
    mix += 0.006 * RNG.standard_normal(len(mix))  # chiado de vinil
    return mix


def eletro():
    mix, b = nova(128)
    progs = [[57, 60, 64], [57, 60, 64], [53, 57, 60], [55, 59, 62]]
    for c in range(8):
        base = c * 4 * b
        ac = progs[c % 4]
        for i in range(4):
            add(mix, base + i * b, kick(0.3, 45, 130))
        for i in range(16):
            vol = 0.09 if i % 4 in (0, 3) else 0.04
            add(mix, base + i * b / 4, lead(ac[(i // 2) % 3] - 12, b / 4, "sq", vol, 12))  # baixo pulsante
        for i in (1, 3):
            add(mix, base + i * b, clap(0.35))
        if c >= 4:  # "drop": lead mais forte
            for i, m in enumerate([81, 79, 76, 79, 81, 84, 81, 79]):
                add(mix, base + i * b / 2, lead(m, b / 2, "saw", 0.05, 4))
    return mix


ESTILOS = {"phonk": phonk, "funk": funk, "trap": trap, "chiptune": chiptune, "synthwave": synthwave,
           "house": house, "lofi": lofi, "eletro": eletro}


def salvar(nome, mix, ffmpeg):
    mix = np.tanh(mix * 1.2)
    mix /= np.max(np.abs(mix)) / 0.85
    os.makedirs(PASTA, exist_ok=True)
    wav = os.path.join(PASTA, nome + ".wav")
    with wave.open(wav, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", wav, "-c:a", "aac", "-b:a", "128k",
                    os.path.join(PASTA, nome + ".m4a")], check=True)
    os.remove(wav)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import video
    for nome, f in ESTILOS.items():
        salvar(nome, f(), video.ffmpeg_exe())
        print("trilha:", nome)
