"""Coloca midia/capa_promos.png como foto de perfil do próprio robô (setMyProfilePhoto)."""
import json, os, urllib.request, uuid
import bot

bot.carregar_env()
from PIL import Image
import io
img = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "midia", "capa_promos.png")).convert("RGB")
img = img.resize((640, 640))
buf = io.BytesIO(); img.save(buf, "JPEG", quality=92)
limite = "----robo" + uuid.uuid4().hex
corpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"photo\"\r\n\r\n"
         + json.dumps({"type": "static", "photo": "attach://foto"}) + "\r\n"
         f"--{limite}\r\nContent-Disposition: form-data; name=\"foto\"; filename=\"foto.jpg\"\r\n"
         f"Content-Type: image/jpeg\r\n\r\n").encode() + buf.getvalue() + f"\r\n--{limite}--\r\n".encode()
req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/setMyProfilePhoto", data=corpo,
                             headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
try:
    print(json.load(urllib.request.urlopen(req, timeout=60)))
except urllib.error.HTTPError as e:
    print("Erro:", e.code, e.read().decode()); raise SystemExit(1)
