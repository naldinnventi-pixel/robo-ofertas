"""Diagnóstico da API do ML: produto de catálogo, preço e preço antigo."""
import json, urllib.error
import bot, ml_busca as m
tok = m.obter_token(bot.ler_estado())
B = "https://api.mercadolibre.com"
for t in ["/products/MLB50196682", "/products/MLB50196682/items", "/highlights/MLB/category/MLB1000",
          "/products/MLB50196682/items?limit=3"]:
    try:
        r = m._get(B + t, tok)
        if isinstance(r, dict):
            print("OK", t, "chaves:", list(r)[:25])
            bb = r.get("buy_box_winner")
            if bb: print("   buy_box_winner:", json.dumps(bb)[:600])
            if "results" in r: print("   results[0]:", json.dumps(r["results"][:1])[:900])
            if "pictures" in r: print("   pic:", json.dumps(r["pictures"][:1])[:200], "| name:", r.get("name"), "| permalink:", r.get("permalink"))
            if "content" in r: print("   content:", json.dumps(r["content"][:4])[:400])
        else:
            print("OK", t, str(r)[:300])
    except urllib.error.HTTPError as e:
        print("ERR", t, e.code, e.read()[:200])
