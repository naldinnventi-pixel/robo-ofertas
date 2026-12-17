import re, urllib.request, urllib.parse
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}
r = urllib.request.urlopen(urllib.request.Request("https://meli.la/2u8XNyt", headers=UA), timeout=30)
u = r.geturl(); p = r.read(4_000_000).decode("utf-8", "ignore")
print("URL:", u)
for k, v in urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query): print("  ", k, "=", v[:200])
ids = re.findall(r'"(MLB\d{6,12})"', p)
print("ids distintos:", len(set(ids)), list(dict.fromkeys(ids))[:15])
print("pares preço:", re.findall(r'"previous_price"\s*:\s*\{\s*"value"\s*:\s*([\d.]+)[^{}]*\}\s*,\s*"current_price"\s*:\s*\{\s*"value"\s*:\s*([\d.]+)', p)[:10])
for m in re.finditer(r'.{0,120}previous_price.{0,200}', p):
    print("  ctx:", m.group(0)[:320]); break
