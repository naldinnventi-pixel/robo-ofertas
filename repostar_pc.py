"""Apaga o post do PC com a arte antiga (id 39) e reposta no tópico de setup com foto real."""
import csv, os
import bot

bot.carregar_env()
est = bot.ler_estado()
try:
    bot.tg("deleteMessage", {"chat_id": est["grupo"], "message_id": 39})
except Exception as e:
    print("não apaguei:", e)
for o in csv.DictReader(open(os.path.join(bot.PASTA, "ofertas.csv"), encoding="utf-8")):
    if o["titulo"].lower().startswith("pc computador slim"):
        import foto_real
        print("galeria:", foto_real.galeria(o["link_afiliado"]))
        print(bot.enviar(o, est["grupo"], est["topicos"]["setup"]).get("message_id"))
        break
