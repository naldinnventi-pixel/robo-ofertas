import bot
l = "https://link.amazon/B05edMJRS"
print("FINAL:", bot.link_amazon_com_tag(l))
print("PAGINA:", bot.ler_pagina_produto(bot.link_amazon_com_tag(l)))
