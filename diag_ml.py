import re, json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}
for u in ["https://www.mercadolivre.com.br/social/samuel10santos06?matt_word=samuel10santos06&matt_tool=96833758",
          "https://www.mercadolivre.com.br/social/samuel10santos06?matt_word=samuel10santos06&matt_tool=96833758&q=ssd"]:
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)
    p = r.read(5_000_000).decode("utf-8", "ignore")
    pares = re.findall(r'"previous_price"\s*:\s*\{\s*"value"\s*:\s*([\d.]+)[^{}]*\}\s*,\s*"current_price"\s*:\s*\{\s*"value"\s*:\s*([\d.]+)', p)
    print("==", u[-30:], r.geturl()[:90], len(p), "pares:", len(pares))
    i = p.find('"previous_price"')
    print("   card:", p[max(0, i-2500):i][-2500:].replace("\n", " ")[:2500])
    print("   urls:", re.findall(r'"url"\s*:\s*"(https://[^"]{20,160})"', p)[:8])
    print("   titles:", re.findall(r'"title"\s*:\s*\{\s*"text"\s*:\s*"([^"]{10,120})"', p)[:6])
