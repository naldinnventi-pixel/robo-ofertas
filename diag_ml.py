"""Diagnóstico: o que as páginas do ML devolvem para o GitHub."""
import re, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}
for u in ["https://www.mercadolivre.com.br/p/MLB18010993", "https://lista.mercadolivre.com.br/ssd",
          "https://meli.la/2u8XNyt", "https://www.mercadolivre.com.br/mais-vendidos/MLB1648"]:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)
        p = r.read(3_000_000).decode("utf-8", "ignore")
        print("==", u, "->", r.geturl()[:110], len(p), "| title:", (re.search(r"<title>(.*?)</title>", p) or [None, ""])[1][:90])
        print("   og:title" in p, "previous_price" in p, "price" in p, p.count("MLB"))
    except Exception as e:
        print("==", u, "ERRO", e)
