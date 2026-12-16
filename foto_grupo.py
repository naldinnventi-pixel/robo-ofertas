"""Coloca midia/capa_promos.png como foto do grupo (robô admin com 'Alterar informações')."""
import json, os, urllib.request, uuid
import bot

bot.carregar_env()
grupo = bot.ler_estado().get("grupo")
limite = "----robo" + uuid.uuid4().hex
foto = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "midia", "capa_promos.png"), "rb").read()
corpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{grupo}\r\n"
         f"--{limite}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"capa.png\"\r\n"
         f"Content-Type: image/png\r\n\r\n").encode() + foto + f"\r\n--{limite}--\r\n".encode()
req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/setChatPhoto", data=corpo,
                             headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
print(json.load(urllib.request.urlopen(req, timeout=60)))
