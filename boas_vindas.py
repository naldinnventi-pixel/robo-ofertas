"""
Posta e fixa a mensagem de boas-vindas no tópico General do grupo.
Rode pelo GitHub: Actions › Tarefas avulsas › Run workflow › boas_vindas
(se rodar de novo, ele apaga a fixada anterior e fixa a nova)
"""

import bot

TEXTO = """👋 <b>Bem-vindo(a) ao Rattech Promos!</b>

Aqui você recebe as melhores ofertas do Mercado Livre, Shopee, Amazon e KaBuM!, com desconto de verdade 🔥

📂 <b>Como funciona</b>
O grupo é dividido em tópicos: Placas de Vídeo, Processadores, Periféricos, Monitores, Consoles, Celulares, Casa, Moda e mais.
🔕 Todas as ofertas são enviadas sem som no grupo. Você pode também silenciar o grupo por completo.

✅ Ofertas novas 24 horas por dia
🔔 <b>Quer receber só o que te interessa?</b> Abra o @achadinhos_tecno_bot, mande /start e escolha categorias ou siga modelos específicos: /seguir RTX 4060, /seguir Ryzen 5 5600, /seguir air fryer. Use /meusalertas para consultar e /parar para cancelar.
⚠️ Preços e estoque mudam rápido: viu, gostou, aproveita!
ℹ️ Os links são de afiliado: você paga o mesmo preço e ajuda o grupo a continuar.

💬 Use o tópico <b>Achadinhos Gerais</b> para pedir algum produto.
💚 Também estamos no WhatsApp: whatsapp.com/channel/0029Vb9UucuInlqN24PgjK1u
📲 Chama os amigos que curtem tecnologia e games!"""


def main():
    bot.carregar_env()
    estado = bot.ler_estado()
    grupo = estado.get("grupo")
    if not grupo:
        raise SystemExit("Grupo ainda não conhecido: mande /ativar no grupo e rode o robô.")
    antiga = estado.get("boas_vindas_id")
    if antiga:
        try:
            bot.tg("unpinChatMessage", {"chat_id": grupo, "message_id": antiga})
            bot.tg("deleteMessage", {"chat_id": grupo, "message_id": antiga})
        except Exception as e:
            print("Não apaguei a anterior:", e)
    msg = bot.tg("sendMessage", {"chat_id": grupo, "text": TEXTO, "parse_mode": "HTML",
                                 "disable_web_page_preview": "true", "disable_notification": "true"})
    try:
        bot.tg("pinChatMessage", {"chat_id": grupo, "message_id": msg["message_id"],
                                  "disable_notification": "true"})
        print("Mensagem fixada no grupo.")
    except Exception as e:
        print("Postei, mas não consegui fixar (o robô precisa da permissão 'Fixar mensagens'):", e)
    estado["boas_vindas_id"] = msg["message_id"]
    bot.salvar_estado(estado)


if __name__ == "__main__":
    main()
