"""
Pacote de ofertas para o WhatsApp: junta as melhores ofertas postadas no grupo do Telegram
desde o último pacote (maior desconto primeiro) e manda no privado do dono, já com a
formatação do WhatsApp (*negrito* e ~riscado~). É só copiar e colar no Canal/Grupo do WhatsApp.

Sai 2x por dia (na rodada do robô de ofertas que cair entre 12h e 13h e entre 18h e 19h).
Também dá para rodar na hora: python whatsapp.py
"""

import os
from datetime import datetime, timedelta, timezone

import bot
import publicar

FUSO = timezone(timedelta(hours=-3))
MAX_OFERTAS = 6
PASTA = os.path.dirname(os.path.abspath(__file__))


def cartaz(ofertas, caminho):
    """Imagem 1080x1350 com os produtos lado a lado (foto, nome, preço) para postar junto com o texto."""
    from PIL import Image, ImageDraw
    import video, video_nativo as vn
    W, H = 1080, 1350
    escuro, azul = (11, 18, 32), (34, 211, 238)
    img = Image.new("RGB", (W, H), escuro)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 62), "OFERTAS TECH DO DIA", font=video.fonte("black", 64), fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, 122), "RATTECH PROMOS · " + datetime.now(FUSO).strftime("%d/%m"),
           font=video.fonte("bold", 34), fill=azul, anchor="mm")
    cols, linhas = 2, 3
    mx, topo, gap = 30, 170, 20
    cw = (W - 2 * mx - gap) // cols
    ch = (H - topo - 110 - gap * (linhas - 1)) // linhas
    for i, o in enumerate(ofertas[:cols * linhas]):
        x0 = mx + (i % cols) * (cw + gap)
        y0 = topo + (i // cols) * (ch + gap)
        d.rounded_rectangle((x0, y0, x0 + cw, y0 + ch), 22, fill=(255, 255, 255))
        try:
            ft = video.baixar_imagem(o["imagem_url"]).convert("RGB")
            caixa_h = ch - 150
            esc = min((cw - 30) / ft.width, caixa_h / ft.height)
            ft = ft.resize((max(1, int(ft.width * esc)), max(1, int(ft.height * esc))))
            img.paste(ft, (x0 + (cw - ft.width) // 2, y0 + 12 + (caixa_h - ft.height) // 2))
        except Exception as e:
            print("cartaz sem foto:", o.get("titulo", "")[:40], e)
        pct = desconto(o)
        if pct:
            d.rounded_rectangle((x0 + 12, y0 + 12, x0 + 140, y0 + 62), 14, fill=(235, 30, 40))
            d.text((x0 + 76, y0 + 37), f"-{pct}%", font=video.fonte("black", 32), fill=(255, 255, 255), anchor="mm")
        nome = vn.nome_curto(o["titulo"])
        fn = video.fonte("extra", 28)
        while d.textlength(nome, font=fn) > cw - 30 and " " in nome:
            nome = nome.rsplit(" ", 1)[0]  # corta na palavra, não no meio
        d.text((x0 + 15, y0 + ch - 132), nome, font=fn, fill=(20, 20, 20))
        de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
        if de and de > por:
            t = bot.reais(de)
            ftd = video.fonte("semi", 26)
            d.text((x0 + 15, y0 + ch - 92), t, font=ftd, fill=(130, 130, 130))
            tw = d.textlength(t, font=ftd)
            d.line((x0 + 13, y0 + ch - 76, x0 + 17 + tw, y0 + ch - 76), fill=(235, 30, 40), width=3)
        d.text((x0 + 15, y0 + ch - 60), bot.reais(por), font=video.fonte("black", 44), fill=(0, 140, 70))
    d.text((W // 2, H - 72), "Links na legenda · mais ofertas no Telegram", font=video.fonte("bold", 32),
           fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, H - 30), "t.me/+318YQYZLKxIxZTcx", font=video.fonte("extra", 30), fill=azul, anchor="mm")
    img.save(caminho, "JPEG", quality=90)
    return caminho


def desconto(o):
    de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
    return round((1 - por / de) * 100) if de and por and de > por else 0


def bloco(o):
    import video_nativo as vn
    linhas = [f"🔥 *{vn.nome_curto(o['titulo'])}*"]
    de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
    if de and por and de > por:
        linhas.append(f"~De {bot.reais(de)}~")
        linhas.append(f"✅ *Por {bot.reais(por)}* (-{desconto(o)}%)")
    elif por:
        linhas.append(f"✅ *Por {bot.reais(por)}*")
    if (o.get("cupom") or "").strip():
        linhas.append(f"🎟️ Cupom: *{o['cupom'].strip()}*")
    linhas.append(f"👉 {o['link_afiliado'].strip()}")
    return "\n".join(linhas)


HORAS = (12, 18)


def talvez_enviar():
    """Chamado a cada rodada do bot.py: envia uma vez por horário (12h e 18h)."""
    agora = datetime.now(FUSO)
    if agora.hour not in HORAS:
        return
    estado = bot.ler_estado()
    vaga = agora.strftime("%Y-%m-%d ") + str(agora.hour)
    if estado.get("whatsapp_vaga") == vaga:
        return
    estado["whatsapp_vaga"] = vaga
    bot.salvar_estado(estado)
    try:
        main()
    except Exception as e:
        print("Pacote do WhatsApp falhou:", e)


def main():
    bot.carregar_env()
    estado = bot.ler_estado()
    dono = int(os.environ.get("TELEGRAM_DONO") or 0) or estado.get("dono")
    if not dono:
        raise SystemExit("Ainda não sei quem é o dono do robô.")
    agora = datetime.now(FUSO)
    try:
        desde = datetime.fromisoformat(estado["whatsapp_ultimo"])
    except (KeyError, ValueError):
        desde = agora - timedelta(hours=12)

    novas = []
    for o in bot.ler_ofertas():
        try:
            quando = datetime.strptime(o.get("enviado_em", ""), "%Y-%m-%d %H:%M").replace(tzinfo=FUSO)
        except ValueError:
            continue
        if quando > desde and (o.get("link_afiliado") or "").strip():
            novas.append(o)
    if not novas:
        print("Nenhuma oferta nova desde o último pacote.")
        return
    import video_nativo as vn
    pc = lambda o: bot.categoria_de(o, vn.TOPICOS_TODOS) in vn.TEMAS_PC
    novas.sort(key=lambda o: (pc(o), desconto(o)), reverse=True)  # tecnologia primeiro
    escolhidas, vistos = [], set()
    for o in novas:  # sem produto repetido
        chave_t = (o.get("titulo") or "").strip().lower()[:60]
        if chave_t in vistos:
            continue
        vistos.add(chave_t)
        escolhidas.append(o)
        if len(escolhidas) >= MAX_OFERTAS:
            break

    texto = ("🛒 *OFERTAS TECH - RATTECH PROMOS*\n"
             f"_{agora.strftime('%d/%m')} · preços podem mudar a qualquer momento_\n\n"
             + "\n\n".join(bloco(o) for o in escolhidas)
             + "\n\n📲 *Quer MAIS ofertas?* No nosso grupo do Telegram tem tudo separado por categoria e um "
               "robô que te avisa no privado quando sai oferta do que você quer:\n👉 t.me/+318YQYZLKxIxZTcx\n\n"
             "_Links de afiliado: você paga o mesmo preço e ajuda o canal._ 💚")
    publicar.enviar_texto_telegram(
        f"🟢 PACOTE PARA O WHATSAPP ({len(escolhidas)} ofertas)\n"
        "1) Salve a imagem abaixo e poste no canal.\n2) Segure o texto › Copiar › cole e envie logo depois 👇", dono)
    try:
        foto = cartaz(escolhidas, os.path.join(PASTA, "midia", "whatsapp_cartaz.jpg"))
        bot.tg_foto({"chat_id": dono, "caption": "Imagem do pacote (salve e poste no WhatsApp)"},
                    open(foto, "rb").read())
        import video
        video.guardar_no_repo(["midia/whatsapp_cartaz.jpg"], "cartaz do WhatsApp")
    except Exception as e:
        print("Cartaz do WhatsApp falhou:", e)
    # texto num bloco de código: no Telegram do celular aparece o botão "Copiar" fixo no bloco
    import html as _html
    bot.tg("sendMessage", {"chat_id": dono, "parse_mode": "HTML",
                           "text": "<pre>" + _html.escape(texto[:3900]) + "</pre>",
                           "link_preview_options": {"is_disabled": True}})
    estado["whatsapp_ultimo"] = agora.isoformat()
    bot.salvar_estado(estado)
    print(f"Pacote enviado com {len(escolhidas)} ofertas.")


if __name__ == "__main__":
    main()
