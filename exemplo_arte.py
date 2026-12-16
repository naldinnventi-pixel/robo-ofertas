"""Mostra pro dono, no privado, qual foto com cenário o robô escolheria para as últimas ofertas."""
import csv, io, os, re
import bot, foto_real
from PIL import Image

bot.carregar_env()
dono = os.environ.get("TELEGRAM_DONO") or bot.ler_estado().get("dono")
linhas = [l for l in csv.DictReader(open(os.path.join(bot.PASTA, "ofertas.csv"), encoding="utf-8")) if l.get("link_afiliado")]
for o in linhas[-4:]:
    pag = foto_real._abrir(o["link_afiliado"]).decode("utf-8", "ignore")
    print("##", o["titulo"][:40], "| tam", len(pag), "| pictures:", '"pictures"' in pag,
          "| ids:", len(set(re.findall(r'(\d{5,7}-ML[A-Z]{1,2}\d+_\d{6})', pag))))
    print("   trechos:", re.findall(r'.{60}D_NQ_NP_[^"]{0,60}', pag)[:3])
    for url in foto_real.galeria(o["link_afiliado"])[:6]:
        try:
            img = Image.open(io.BytesIO(foto_real._abrir(url)))
            print("   ", url, img.size, "branco" if foto_real.fundo_branco(img) else "CENARIO")
        except Exception as e:
            print("   ", url, "erro", e)
