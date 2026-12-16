"""Gera artes de exemplo das últimas ofertas da fila e manda pro dono no Telegram (antes/depois)."""
import csv, json, os, uuid, urllib.request
import bot, arte

bot.carregar_env()
dono = os.environ.get("TELEGRAM_DONO") or bot.ler_estado().get("dono")
linhas = [l for l in csv.DictReader(open(os.path.join(bot.PASTA, "ofertas.csv"), encoding="utf-8")) if l.get("imagem_url")]
os.makedirs("midia/exemplos", exist_ok=True)
feitos = 0
for o in reversed(linhas):
    if feitos >= 4:
        break
    tema = bot.categoria_de(o, list(arte.TEMAS)) or "geral"
    try:
        jpg = arte.vitrine(o, tema)
    except Exception as e:
        print("falhou", o["titulo"][:40], e); continue
    if not jpg:
        print("sem fundo branco:", o["titulo"][:40]); continue
    feitos += 1
    open(f"midia/exemplos/arte{feitos}.jpg", "wb").write(jpg)
    lim = "----r" + uuid.uuid4().hex
    corpo = (f"--{lim}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{dono}\r\n"
             f"--{lim}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\nExemplo da arte nova: {o['titulo'][:80]}\r\n"
             f"--{lim}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"a.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n").encode() \
            + jpg + f"\r\n--{lim}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendPhoto", data=corpo,
                                 headers={"Content-Type": f"multipart/form-data; boundary={lim}"})
    print(json.load(urllib.request.urlopen(req, timeout=60))["ok"], o["titulo"][:50], tema)
