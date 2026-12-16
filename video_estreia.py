"""Vídeo com as melhores ofertas da FILA (ainda não postadas) — para postar na hora."""
import os, shutil
import bot, publicar, ofertas_diario as od

bot.carregar_env()
fila = [o for o in bot.ler_ofertas() if not (o.get("enviado_em") or "").strip() and bot.numero(o.get("preco_por"))]
fila.sort(key=lambda o: (bool((o.get("imagem_url") or "").startswith("http")), od.desconto(o)), reverse=True)
escolhidas = fila[:5]
if not escolhidas:
    raise SystemExit("Fila vazia.")
os.makedirs("saida", exist_ok=True)
legenda = od.gerar(escolhidas, "saida/estreia.mp4")
shutil.copy("saida/estreia.mp4", "midia/estreia.mp4")
open("midia/estreia_legenda.txt", "w", encoding="utf-8").write(legenda)
dono = int(os.environ.get("TELEGRAM_DONO") or 0) or bot.ler_estado().get("dono")
publicar.enviar_video_telegram("saida/estreia.mp4", "🎬 VÍDEO DE ESTREIA (5 melhores da fila). Legenda na próxima mensagem 👇", dono)
publicar.enviar_texto_telegram(legenda, dono)
print("Vídeo de estreia gerado com", len(escolhidas), "ofertas")
