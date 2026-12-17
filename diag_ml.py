import bot
l = bot.link_amazon_com_tag("https://link.amazon/B05edMJRS")
print("FINAL:", l)
print("PAGINA:", bot.ler_pagina_produto(l))
