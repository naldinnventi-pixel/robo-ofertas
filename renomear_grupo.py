"""Troca o nome e a descrição do grupo (o robô precisa ser admin com 'Alterar informações')."""
import bot

NOME = "Rattech Promos | Ofertas Gamer"
DESCRICAO = ("🔥 Ofertas gamer e tech do Mercado Livre todo dia, separadas por tópicos. "
             "Silencie o que não quiser ver. Links de afiliado: você paga o mesmo preço. "
             "Instagram: @rattechpromos")

bot.carregar_env()
grupo = bot.ler_estado().get("grupo")
bot.tg("setChatTitle", {"chat_id": grupo, "title": NOME})
print("Nome trocado para:", NOME)
try:
    bot.tg("setChatDescription", {"chat_id": grupo, "description": DESCRICAO})
    print("Descrição atualizada.")
except Exception as e:
    print("Descrição não mudou:", e)
