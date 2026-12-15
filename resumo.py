"""Resumo do dia no privado da dona do robô (roda por volta das 21h40)."""

import csv
import os
from datetime import datetime, timedelta, timezone

import bot
import publicar

FUSO = timezone(timedelta(hours=-3))
PASTA = os.path.dirname(os.path.abspath(__file__))


def main():
    bot.carregar_env()
    estado = bot.ler_estado()
    dono = int(os.environ.get("TELEGRAM_DONO") or 0) or estado.get("dono")
    if not dono:
        raise SystemExit("Ainda não sei quem é a dona do robô.")
    hoje = datetime.now(FUSO).strftime("%Y-%m-%d")
    ofertas = bot.ler_ofertas()
    postadas = [o for o in ofertas if (o.get("enviado_em") or "").startswith(hoje)]
    fila = [o for o in ofertas if not (o.get("enviado_em") or "").strip()]
    auto = sum(1 for o in postadas if o.get("ml_id"))

    proximo = "—"
    arq = os.path.join(PASTA, "rattech", "posts.csv")
    if os.path.exists(arq):
        posts = list(csv.DictReader(open(arq, encoding="utf-8-sig")))
        prox = next((p for p in posts if not (p.get("publicado_em") or "").strip()), None)
        proximo = prox["gancho"] if prox else posts[0]["gancho"]

    busca = "✅ ligada" if os.environ.get("ML_APP_ID") or estado.get("ml", {}).get("token") else \
            "⏳ esperando a aprovação do app no Mercado Livre"
    ig = ", ".join(estado.get("instagram", {}).keys()) or "ainda não conectado"

    texto = (f"🌙 Resumo de hoje ({datetime.now(FUSO).strftime('%d/%m')})\n\n"
             f"📢 Ofertas postadas no grupo: {len(postadas)} ({auto} achadas sozinho)\n"
             f"📥 Na fila para amanhã: {len(fila)}\n"
             f"🔎 Busca automática no ML: {busca}\n"
             f"📸 Instagram automático: {ig}\n"
             f"🟦 Post Rattech de amanhã: {proximo}\n\n"
             f"💡 Mande links de ofertas aqui a qualquer hora que eu coloco na fila.")
    publicar.enviar_texto_telegram(texto, dono)
    print(texto)


if __name__ == "__main__":
    main()
