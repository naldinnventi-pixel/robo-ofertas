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


def desconto(o):
    de, por = bot.numero(o.get("preco_de")), bot.numero(o.get("preco_por"))
    return round((1 - por / de) * 100) if de and por and de > por else 0


def bloco(o):
    linhas = [f"🔥 *{o['titulo'].strip()[:90]}*"]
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

    texto = ("🛒 *OFERTAS RATTECH PROMOS*\n"
             f"_{agora.strftime('%d/%m')} · preços podem mudar a qualquer momento_\n\n"
             + "\n\n".join(bloco(o) for o in escolhidas)
             + "\n\n📲 Mais ofertas no Telegram: t.me/+318YQYZLKxIxZTcx\n"
             "_Links de afiliado: você paga o mesmo preço._")
    publicar.enviar_texto_telegram(
        f"🟢 PACOTE PARA O WHATSAPP ({len(escolhidas)} ofertas)\n"
        "Segure a mensagem abaixo › Copiar › cole no seu Canal ou Grupo do WhatsApp 👇", dono)
    publicar.enviar_texto_telegram(texto[:4000], dono)
    estado["whatsapp_ultimo"] = agora.isoformat()
    bot.salvar_estado(estado)
    print(f"Pacote enviado com {len(escolhidas)} ofertas.")


if __name__ == "__main__":
    main()
