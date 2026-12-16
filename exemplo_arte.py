"""Mostra pro dono, no privado, qual foto com cenário o robô escolheria para as últimas ofertas."""
import csv, os
import bot, foto_real

bot.carregar_env()
dono = os.environ.get("TELEGRAM_DONO") or bot.ler_estado().get("dono")
linhas = [l for l in csv.DictReader(open(os.path.join(bot.PASTA, "ofertas.csv"), encoding="utf-8")) if l.get("link_afiliado")]
for o in linhas[-10:]:
    try:
        url = foto_real.melhor_foto(o)
    except Exception as e:
        print("erro", o["titulo"][:40], e); continue
    print(o["titulo"][:50], "->", url)
    if url:
        bot.tg("sendPhoto", {"chat_id": dono, "photo": url, "caption": "Foto escolhida: " + o["titulo"][:80]})
