import urllib.request, urllib.error, http.client, urllib.parse
l = "https://link.amazon/B05edMJRS"
for metodo in ("HEAD", "GET"):
    c = http.client.HTTPSConnection("link.amazon", timeout=20)
    c.request(metodo, "/B05edMJRS", headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0"})
    r = c.getresponse()
    print("RESP", metodo, r.status, r.getheader("Location"), r.read(300)[:300] if metodo == "GET" else "")
