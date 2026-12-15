"""Gera uma trilha instrumental própria (sem direitos autorais) para os vídeos: midia/trilha.wav"""
import os, wave
import numpy as np

SR, BPM = 44100, 112
beat = 60 / BPM
dur = 32 * beat                       # 8 compassos (~17s), toca em loop se precisar
t = np.arange(int(SR * dur)) / SR
mix = np.zeros_like(t)

def nota(f): return 440 * 2 ** ((f - 69) / 12)
acordes = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]   # Am F C G
for i in range(8):
    ac = acordes[i % 4]
    ini, fim = int(i * 4 * beat * SR), int((i + 1) * 4 * beat * SR)
    seg = t[ini:fim] - t[ini]
    env = np.minimum(1, seg / 0.08) * np.exp(-seg * 0.35)
    for n in ac:                                  # pad suave
        f = nota(n)
        mix[ini:fim] += 0.07 * env * (np.sin(2*np.pi*f*seg) + 0.3*np.sin(2*np.pi*2*f*seg))
    baixo = nota(ac[0] - 12)
    for b in range(4):                            # baixo em semínimas
        s0 = ini + int(b * beat * SR); s1 = s0 + int(beat * SR * 0.9)
        sb = t[s0:s1] - t[s0]
        mix[s0:s1] += 0.16 * np.exp(-sb * 4) * np.sin(2*np.pi*baixo*sb)
    for b in range(8):                            # arpejo em colcheias
        s0 = ini + int(b * beat / 2 * SR); s1 = s0 + int(beat / 2 * SR)
        sa = t[s0:s1] - t[s0]
        f = nota(ac[b % 3] + 12)
        mix[s0:s1] += 0.05 * np.exp(-sa * 7) * np.sin(2*np.pi*f*sa)

for b in range(32):                               # bumbo, palma e chimbal
    s0 = int(b * beat * SR)
    n = int(0.25 * SR); sk = np.arange(n) / SR
    if s0 + n < len(mix):
        mix[s0:s0+n] += 0.45 * np.exp(-sk * 18) * np.sin(2*np.pi*(55 + 90*np.exp(-sk*30))*sk)
        if b % 2 == 1:
            mix[s0:s0+n] += 0.10 * np.exp(-sk * 25) * np.random.default_rng(b).standard_normal(n)
    h0 = int((b + 0.5) * beat * SR); hn = int(0.05 * SR)
    if h0 + hn < len(mix):
        mix[h0:h0+hn] += 0.04 * np.exp(-np.arange(hn)/SR*80) * np.random.default_rng(100+b).standard_normal(hn)

mix /= np.max(np.abs(mix)) / 0.8
saida = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trilha.wav")  # depois: ffmpeg -i trilha.wav trilha.m4a
with wave.open(saida, "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
print("Trilha gerada:", saida, f"{dur:.1f}s")
