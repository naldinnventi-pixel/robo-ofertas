"""Diagnóstico da API do ML: quais endpoints o token do app consegue usar."""
import json, urllib.request, urllib.parse, urllib.error
import bot, ml_busca as m
est = bot.ler_estado()
tok = m.obter_token(est)
print("token ok:", bool(tok))
try:
    me = m._get("https://api.mercadolibre.com/users/me", tok); print("users/me:", me.get("id"), me.get("nickname"))
except urllib.error.HTTPError as e:
    print("users/me:", e.code, e.read()[:200])
testes = [
    "/sites/MLB/search?q=ssd&limit=3",
    "/sites/MLB/search?category=MLB1648&limit=3",
    "/highlights/MLB/category/MLB1648",
    "/products/search?status=active&site_id=MLB&q=ssd%20kingston",
    "/sites/MLB/categories",
    "/items?ids=MLB4091532207",
    "/seller-promotions/promotions?promotion_type=DEAL",
    "/trends/MLB",
]
for t in testes:
    for usar in (tok, None):
        try:
            r = m._get("https://api.mercadolibre.com" + t, usar)
            print("OK ", "token" if usar else "anon", t, str(r)[:250])
        except urllib.error.HTTPError as e:
            print("ERR", "token" if usar else "anon", t, e.code, e.read()[:200])
