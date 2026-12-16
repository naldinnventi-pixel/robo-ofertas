"""Diagnóstico: o que a Shopee entrega para cada tipo de visitante."""
import re, urllib.request, json
LINK = "https://s.shopee.com.br/4ql2621hq8"
for ua in ["TelegramBot (like TwitterBot)", "facebookexternalhit/1.1", "WhatsApp/2.23",
           "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"]:
    try:
        r = urllib.request.urlopen(urllib.request.Request(LINK, headers={"User-Agent": ua, "Accept-Language": "pt-BR"}), timeout=30)
        p = r.read(3_000_000).decode("utf-8", "ignore")
        print("==", ua, r.geturl()[:120], len(p))
        for m in re.findall(r'<meta[^>]+(?:og:|product:|twitter:)[^>]+>', p)[:15]:
            print("   ", m[:200])
        for k in ["price", "price_min", "price_before_discount", "R\\$"]:
            print("   ", k, re.findall(r'.{0,40}' + k + r'.{0,60}', p)[:3])
    except Exception as e:
        print("==", ua, "ERRO", e)
