"""
Vídeo diário das promoções (Rattech Promos): junta as melhores ofertas postadas nas
últimas 24h (maior desconto primeiro), gera um vídeo vertical e:
  - manda no seu privado do Telegram, pronto para compartilhar no TikTok
  - publica no Instagram como Reels (se a API da Meta estiver configurada)

Uso:  python ofertas_diario.py           (normal)
      python ofertas_diario.py --teste   (só gera o vídeo em saida/)
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone

import bot
import publicar
import video as v

PASTA = os.path.dirname(os.path.abspath(__file__))
MARCA = json.load(open(os.path.join(PASTA, "marca.json"), encoding="utf-8"))["achadinhos"]
FUSO = timezone(timedelta(hours=-3))
MAX_OFERTAS = 4


def desconto(o):
    de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
    return round((1 - por / de) * 100) if de and por and de > por else 0


def escolher_ofertas(ofertas):
    limite = datetime.now(FUSO) - timedelta(hours=24)
    recentes = []
    for o in ofertas:
        try:
            quando = datetime.strptime(o.get("enviado_em", ""), "%Y-%m-%d %H:%M").replace(tzinfo=FUSO)
        except ValueError:
            continue
        if quando >= limite and bot.numero(o.get("preco_por")):
            recentes.append(o)
    recentes.sort(key=lambda o: (bool((o.get("imagem_url") or "").startswith("http")), desconto(o)), reverse=True)
    return recentes[:MAX_OFERTAS]


def base(n, total):
    img, d = v.tela(MARCA["cor_fundo"])
    destaque = v.cor(MARCA["cor_destaque"])
    largura = (v.W - 160 - (total - 1) * 12) / total
    for i in range(total):
        x0 = 80 + i * (largura + 12)
        d.rounded_rectangle([x0, 60, x0 + largura, 68], 4, fill=destaque if i <= n else v.cor("#FFFFFF", 50))
    f = v.fonte("black", 50)
    p1, p2 = MARCA.get("cabecalho", ["RATTECH", "PROMOS"])
    d.text((80, 110), p1, font=f, fill=v.cor(MARCA["cor_texto"]))
    d.text((80 + d.textlength(p1 + " ", font=f), 110), p2, font=f, fill=destaque)
    return img, d


def cena_intro(qtd, total):
    img, d = base(0, total)
    destaque, branco = v.cor(MARCA["cor_destaque"]), v.cor(MARCA["cor_texto"])
    hoje = datetime.now(FUSO).strftime("%d/%m")
    fs = v.fonte("bold", 48)
    d.rounded_rectangle([80, 600, 80 + d.textlength(f"HOJE · {hoje}", font=fs) + 60, 684], 42, fill=destaque)
    d.text((110, 614), f"HOJE · {hoje}", font=fs, fill=v.cor(MARCA["cor_fundo"]))
    f = v.fonte("black", 150)
    d.text((80, 730), "OFERTAS", font=f, fill=branco)
    d.text((80, 900), "DO DIA", font=f, fill=destaque)
    fm = v.fonte("semi", 54)
    d.text((80, 1110), (f"{qtd} achados com desconto" if qtd > 1 else "1 achado com desconto"), font=fm, fill=v.cor("#FFFFFF", 200))
    d.text((80, 1180), "no Mercado Livre", font=fm, fill=v.cor("#FFFFFF", 200))
    return img


def cena_oferta(o, n, total):
    img, d = base(n, total)
    destaque, branco = v.cor(MARCA["cor_destaque"]), v.cor(MARCA["cor_texto"])
    # cartão branco com a foto do produto
    d.rounded_rectangle([80, 230, v.W - 80, 1010], 40, fill=v.cor("#FFFFFF"))
    foto = v.baixar_imagem(o.get("imagem_url"))
    if foto:
        v.colar_contido(img, foto, (130, 270, v.W - 130, 970))
    else:
        fx = v.fonte("black", 90)
        d.text(((v.W - d.textlength("OFERTA", font=fx)) / 2, 560), "OFERTA", font=fx, fill=v.cor(MARCA["cor_fundo"]))
    pct = desconto(o)
    if pct:
        fp = v.fonte("black", 64)
        txt = f"-{pct}%"
        lw = d.textlength(txt, font=fp)
        d.rounded_rectangle([v.W - 120 - lw - 50, 250, v.W - 100, 350], 30, fill=destaque)
        d.text((v.W - 100 - 25 - lw, 262), txt, font=fp, fill=v.cor(MARCA["cor_fundo"]))
    ft = v.fonte("bold", 58)
    linhas = v.quebrar(d, o.get("titulo", ""), ft, v.W - 160, max_linhas=3)
    y = v.texto_bloco(d, linhas, ft, 80, 1060, branco, entre=1.18)
    de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
    y += 30
    if de and por and de > por:
        fd = v.fonte("semi", 54)
        txt = f"De {bot.reais(de)}"
        d.text((80, y), txt, font=fd, fill=v.cor("#FFFFFF", 150))
        tw = d.textlength(txt, font=fd)
        d.line([80, y + 34, 80 + tw, y + 34], fill=v.cor("#FF5A5A"), width=6)
        y += 80
    fpor = v.fonte("black", 120)
    d.text((80, y), f"{bot.reais(por)}" if por else "", font=fpor, fill=destaque)
    fl = v.fonte("semi", 44)
    d.text((80, v.H - 170), "Link no grupo do Telegram (link na bio)", font=fl, fill=v.cor("#FFFFFF", 190))
    return img


def cena_final(total):
    img, d = base(total - 1, total)
    destaque, branco = v.cor(MARCA["cor_destaque"]), v.cor(MARCA["cor_texto"])
    f = v.fonte("black", 112)
    d.text((80, 560), "Quer receber", font=f, fill=branco)
    d.text((80, 690), "as ofertas", font=f, fill=branco)
    d.text((80, 820), "primeiro?", font=f, fill=destaque)
    fm = v.fonte("bold", 60)
    d.rounded_rectangle([80, 1050, v.W - 80, 1190], 30, fill=destaque)
    txt = "Entre no grupo grátis"
    d.text(((v.W - d.textlength(txt, font=fm)) / 2, 1088), txt, font=fm, fill=v.cor(MARCA["cor_fundo"]))
    fs = v.fonte("semi", 50)
    for i, linha in enumerate(["Link na bio", "Telegram · Rattech Promos"]):
        d.text(((v.W - d.textlength(linha, font=fs)) / 2, 1250 + i * 70), linha, font=fs, fill=v.cor("#FFFFFF", 200))
    return img


def gerar(escolhidas, saida):
    total = len(escolhidas) + 2
    cenas = [cena_intro(len(escolhidas), total)]
    cenas += [cena_oferta(o, i + 1, total) for i, o in enumerate(escolhidas)]
    cenas.append(cena_final(total))
    v.montar_video(cenas, saida, segundos_por_cena=3.0)
    itens = "\n".join(f"🔥 {o['titulo'][:70]} — {bot.reais(bot.numero(o['preco_por']))}"
                      + (f" (-{desconto(o)}%)" if desconto(o) else "") for o in escolhidas)
    return (f"Ofertas do dia no Mercado Livre por {MARCA['instagram']} 👇\n\n{itens}\n\n"
            f"📲 Os links estão no nosso grupo do Telegram (link na bio).\n"
            f"Preços podem mudar a qualquer momento. Links de afiliado.\n\n{MARCA['hashtags']}")


def main():
    if os.environ.get("VIDEO_ESTILO", "nativo") == "nativo":  # estilo "feito no celular", aprovado em 16/12
        import video_nativo
        video_nativo.main()
        try:  # + 3 vídeos de divulgação do grupo (pedido de 17/12)
            import video_divulga
            video_divulga.main()
        except Exception as e:
            print("Vídeos de divulgação falharam:", e)
        try:  # + vídeo de um serviço da Rattech (rodízio)
            import video_servicos
            video_servicos.main()
        except Exception as e:
            print("Vídeo de serviço da Rattech falhou:", e)
        return
    bot.carregar_env()
    teste = "--teste" in sys.argv
    escolhidas = escolher_ofertas(bot.ler_ofertas())
    if not escolhidas:
        print("Nenhuma oferta com preço nas últimas 24h: sem vídeo hoje.")
        return
    os.makedirs(os.path.join(PASTA, "saida"), exist_ok=True)
    saida = os.path.join(PASTA, "saida", "ofertas.mp4")
    legenda = gerar(escolhidas, saida)
    print("Vídeo gerado:", saida, "|", len(escolhidas), "ofertas")
    if teste:
        print(legenda)
        return

    estado = bot.ler_estado()
    dono = int(os.environ.get("TELEGRAM_DONO") or 0) or estado.get("dono")
    no_ig = False
    if publicar.instagram_configurado("ACHADINHOS"):
        try:
            publicar.publicar_reel(estado, "ACHADINHOS", saida, legenda)
            no_ig = True
        except Exception as e:
            print("Instagram falhou:", e)
            if dono:
                publicar.enviar_texto_telegram(f"⚠️ Não consegui postar no Instagram @rattechpromos: {e}"[:3500], dono)
    if dono:
        aviso = "✅ Já postei no Instagram @rattechpromos.\n" if no_ig else "📌 Poste no Instagram e no TikTok.\n"
        publicar.enviar_video_telegram(
            saida, f"🎬 VÍDEO DAS OFERTAS DE HOJE\n{aviso}Toque no vídeo › Compartilhar › TikTok "
                   f"(escolha uma música em alta lá). Legenda na próxima mensagem 👇", dono)
        publicar.enviar_texto_telegram(legenda, dono)
    bot.salvar_estado(estado)


if __name__ == "__main__":
    main()
