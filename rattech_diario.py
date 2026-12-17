"""
Post diário da Rattech: pega o próximo tema de rattech/posts.csv, gera um vídeo vertical
com a marca, manda no seu privado do Telegram (para story/TikTok) e publica no Instagram
@rattech.br como Reels (se a API da Meta estiver configurada).

Uso:  python rattech_diario.py            (normal)
      python rattech_diario.py --teste    (só gera o vídeo em saida/, não envia nada)
"""

import csv
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import bot
import publicar
import video as v

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ = os.path.join(PASTA, "rattech", "posts.csv")
MARCA = json.load(open(os.path.join(PASTA, "marca.json"), encoding="utf-8"))["rattech"]
FUSO = timezone(timedelta(hours=-3))


def cabecalho(img, d, numero_cena, total):
    fundo, destaque, branco = MARCA["cor_fundo"], v.cor(MARCA["cor_destaque"]), v.cor(MARCA["cor_texto"])
    d.rectangle([0, 0, v.W, 14], fill=destaque)
    f = v.fonte("black", 54)
    d.text((80, 110), "RAT", font=f, fill=branco)
    d.text((80 + d.textlength("RAT", font=f), 110), "TECH", font=f, fill=destaque)
    # barrinhas de progresso (estilo stories)
    largura = (v.W - 160 - (total - 1) * 12) / total
    for i in range(total):
        x0 = 80 + i * (largura + 12)
        d.rounded_rectangle([x0, 60, x0 + largura, 68], 4,
                            fill=destaque if i <= numero_cena else v.cor("#FFFFFF", 50))
    rod = v.fonte("semi", 40)
    texto = f"{MARCA['instagram']}  ·  {MARCA['cidade']}"
    d.text(((v.W - d.textlength(texto, font=rod)) / 2, v.H - 150), texto, font=rod, fill=v.cor("#FFFFFF", 170))


def cena_gancho(gancho, total):
    img, d = v.tela(MARCA["cor_fundo"])
    cabecalho(img, d, 0, total)
    destaque = v.cor(MARCA["cor_destaque"])
    selo = v.fonte("bold", 40)
    txt = "DICA RATTECH"
    lw = d.textlength(txt, font=selo)
    d.rounded_rectangle([80, 620, 80 + lw + 60, 700], 40, fill=destaque)
    d.text((110, 636), txt, font=selo, fill=v.cor(MARCA["cor_fundo"]))
    f = v.fonte("black", 104)
    linhas = v.quebrar(d, gancho, f, v.W - 160, max_linhas=6)
    y = v.texto_bloco(d, linhas, f, 80, 750, v.cor(MARCA["cor_texto"]), entre=1.1)
    d.rounded_rectangle([80, y + 40, 320, y + 58], 9, fill=destaque)
    seta = v.fonte("semi", 44)
    d.text((80, y + 110), "Veja as 3 dicas ↓", font=seta, fill=v.cor("#FFFFFF", 160))
    return img


def cena_ponto(n, texto, total):
    img, d = v.tela(MARCA["cor_fundo"])
    cabecalho(img, d, n, total)
    destaque = v.cor(MARCA["cor_destaque"])
    d.ellipse([80, 640, 300, 860], fill=destaque)
    fn = v.fonte("black", 140)
    num = str(n)
    d.text((190 - d.textlength(num, font=fn) / 2, 662), num, font=fn, fill=v.cor(MARCA["cor_fundo"]))
    f = v.fonte("extra", 92)
    linhas = v.quebrar(d, texto, f, v.W - 160, max_linhas=6)
    v.texto_bloco(d, linhas, f, 80, 940, v.cor(MARCA["cor_texto"]), entre=1.15)
    return img


def cena_cta(total):
    img, d = v.tela(MARCA["cor_fundo"])
    cabecalho(img, d, total - 1, total)
    destaque, branco = v.cor(MARCA["cor_destaque"]), v.cor(MARCA["cor_texto"])
    f1, f2 = v.fonte("extra", 96), v.fonte("black", 120)
    d.text((80, 600), "Precisa de ajuda?", font=f1, fill=branco)
    d.text((80, 730), "Chama a", font=f2, fill=branco)
    d.text((80, 870), "Rattech!", font=f2, fill=destaque)
    fi = v.fonte("bold", 58)
    d.rounded_rectangle([80, 1080, v.W - 80, 1220], 30, fill=destaque)
    whats = f"WhatsApp {MARCA['whatsapp']}"
    d.text(((v.W - d.textlength(whats, font=fi)) / 2, 1118), whats, font=fi, fill=v.cor(MARCA["cor_fundo"]))
    fs = v.fonte("semi", 50)
    d.text(((v.W - d.textlength(MARCA["site"], font=fs)) / 2, 1270), MARCA["site"], font=fs, fill=branco)
    fsl = v.fonte("medium", 42)
    linhas = v.quebrar(d, MARCA["slogan"], fsl, v.W - 200)
    v.texto_bloco(d, linhas, fsl, v.W / 2, 1420, v.cor("#FFFFFF", 190), centro=True)
    return img


def proximo_post():
    with open(ARQ, newline="", encoding="utf-8-sig") as f:
        posts = list(csv.DictReader(f))
    for p in posts:
        if not (p.get("publicado_em") or "").strip():
            return posts, p
    # acabou a lista: recomeça do início
    for p in posts:
        p["publicado_em"] = ""
    return posts, posts[0]


def salvar(posts):
    with open(ARQ, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(posts[0].keys()))
        w.writeheader()
        w.writerows(posts)


def gerar(post, saida):
    pontos = [post[k] for k in ("ponto1", "ponto2", "ponto3") if (post.get(k) or "").strip()]
    total = 2 + len(pontos)
    cenas = [cena_gancho(post["gancho"], total)]
    cenas += [cena_ponto(i + 1, p, total) for i, p in enumerate(pontos)]
    cenas.append(cena_cta(total))
    v.montar_video(cenas, saida, segundos_por_cena=3.4)
    legenda = (f"{post['gancho']}\n\n{post['legenda']}\n\n"
               f"📲 WhatsApp: {MARCA['whatsapp']}\n🌐 {MARCA['site']}\n📍 {MARCA['cidade']}\n\n{MARCA['hashtags']}")
    return legenda


def main():
    bot.carregar_env()
    teste = "--teste" in sys.argv
    posts, post = proximo_post()
    os.makedirs(os.path.join(PASTA, "saida"), exist_ok=True)
    saida = os.path.join(PASTA, "saida", "rattech.mp4")
    legenda = gerar(post, saida)
    print("Vídeo gerado:", saida, "| tema:", post["gancho"])
    if teste:
        print(legenda)
        return
    import shutil
    pasta_midia = os.path.join(PASTA, "midia")
    shutil.copy(saida, os.path.join(pasta_midia, "rattech_hoje.mp4"))
    open(os.path.join(pasta_midia, "rattech_hoje_legenda.txt"), "w", encoding="utf-8").write(legenda)
    v.guardar_no_repo(["midia/rattech_hoje.mp4", "midia/rattech_hoje_legenda.txt", "midia/trilhas/ultimas.txt"], "vídeo da Rattech de hoje")

    estado = bot.ler_estado()
    dono = int(os.environ.get("TELEGRAM_DONO") or 0) or estado.get("dono")
    publicado_ig = False
    if publicar.instagram_configurado("RATTECH"):
        try:
            publicar.publicar_reel(estado, "RATTECH", saida, legenda)
            publicado_ig = True
        except Exception as e:
            print("Instagram falhou:", e)
            if dono:
                publicar.enviar_texto_telegram(f"⚠️ Não consegui postar no Instagram da Rattech: {e}"[:3500], dono)
    if dono:
        aviso = ("✅ Já postei no Instagram @rattech.br.\n" if publicado_ig else
                 "📌 Poste no Instagram @rattech.br às 14h (Reels ou Story).\n")
        publicar.enviar_video_telegram(
            saida, f"🟦 POST RATTECH DE HOJE\n{aviso}Toque no vídeo › Compartilhar para o TikTok/Story.\n"
                   f"A legenda pronta vem na próxima mensagem 👇", dono)
        publicar.enviar_texto_telegram(legenda, dono)
    post["publicado_em"] = datetime.now(FUSO).strftime("%Y-%m-%d %H:%M")
    salvar(posts)
    bot.salvar_estado(estado)


if __name__ == "__main__":
    main()
