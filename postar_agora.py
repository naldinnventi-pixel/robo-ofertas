"""Posta AGORA toda a fila no grupo (ignora o horário), em rodadas de 1 oferta por tópico."""
import os
os.environ.update(HORARIO_INICIO="0", HORARIO_FIM="24", POR_RODADA="15", BUSCA_AUTOMATICA="0")
import bot

bot.carregar_env()
for i in range(10):
    antes = sum(1 for o in bot.ler_ofertas() if not (o.get("enviado_em") or "").strip())
    if not antes:
        break
    bot.rodada()
    depois = sum(1 for o in bot.ler_ofertas() if not (o.get("enviado_em") or "").strip())
    if depois == antes:
        break
print("Fila restante:", depois)
