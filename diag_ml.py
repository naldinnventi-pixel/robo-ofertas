"""Diagnóstico: mais vendidos de uma categoria + preço lido da página do produto."""
import json, urllib.error
import bot, ml_busca as m
tok = m.obter_token(bot.ler_estado())
B = "https://api.mercadolibre.com"
h = m._get(B + "/highlights/MLB/category/MLB1648", tok)["content"][:6]
for c in h:
    pid = c["id"]
    try:
        p = m._get(B + f"/products/{pid}", tok) if c["type"] == "PRODUCT" else {}
        bb = p.get("buy_box_winner") or {}
        print(c["type"], pid, "|", p.get("name"), "| bb:", bb.get("price"), bb.get("original_price"))
    except urllib.error.HTTPError as e:
        print(c["type"], pid, "api", e.code)
    url = f"https://www.mercadolivre.com.br/p/{pid}" if c["type"] == "PRODUCT" else f"https://www.mercadolivre.com.br/up/{pid}"
    print("   página:", bot.ler_pagina_produto(url))
