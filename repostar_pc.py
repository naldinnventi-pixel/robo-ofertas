"""Reposta o 'Pc Computador Slim' no tópico Gabinete, cadeira e setup (tinha caído em SSD)."""
import csv, os
import bot

bot.carregar_env()
est = bot.ler_estado()
for o in csv.DictReader(open(os.path.join(bot.PASTA, "ofertas.csv"), encoding="utf-8")):
    if o["titulo"].lower().startswith("pc computador slim"):
        print(bot.enviar(o, est["grupo"], est["topicos"]["setup"]).get("message_id"))
        break
