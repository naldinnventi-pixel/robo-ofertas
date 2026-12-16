"""Reposta no tópico certo ofertas que caíram no tópico errado (hoje: fonte Redragon que foi para Achadinhos Gerais)."""
import csv, os
import bot

bot.carregar_env()
est = bot.ler_estado()
for o in csv.DictReader(open(os.path.join(bot.PASTA, "ofertas.csv"), encoding="utf-8")):
    if o["titulo"].lower().startswith("fonte redragon") and o.get("enviado_em", "").startswith("2026-12-16"):
        r = bot.enviar(o, est["grupo"], est["topicos"]["fontes"])
        print("reenviado:", o["titulo"][:50], r.get("message_id"))
