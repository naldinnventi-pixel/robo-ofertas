import bot, ml_busca as m
est = bot.ler_estado(); of = bot.ler_ofertas()
novas = m.buscar_por_vitrine(est, of, set(), maximo=10, sementes_por_rodada=3)
for o in novas: print("ACHEI", bot.categoria_de(o, ["placas","processadores","placamae","memoria","armazenamento","fontes","perifericos","monitores","consoles","setup","notebooks","eletronicos","casa","moda","geral"]), "|", o["titulo"], "|", o["preco_de"], "->", o["preco_por"], "|", o["link_afiliado"][:110], "|", o["imagem_url"][-40:])
