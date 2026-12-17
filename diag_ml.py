import re, json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}
r = urllib.request.urlopen(urllib.request.Request("https://meli.la/2u8XNyt", headers=UA), timeout=30)
p = r.read(5_000_000).decode("utf-8", "ignore")
idx = [m.start() for m in re.finditer('"previous_price"', p)]
i = idx[3]
print("CARD-ANTES:", p[i-3500:i].replace("\n", " "))
print("CARD-DEPOIS:", p[i:i+1500].replace("\n", " "))
print("PERMALINKS:", re.findall(r'"(?:permalink|url|link)"\s*:\s*"(https?://[^"]*mercadoli[^"]{10,200})"', p)[:12])
