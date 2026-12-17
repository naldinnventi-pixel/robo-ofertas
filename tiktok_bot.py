"""Bot do TikTok, 100% automático: escolhe o produto, faz o vídeo de achadinho, escreve a legenda e posta.

  python tiktok_bot.py            -> faz e posta UM vídeo agora
  python tiktok_bot.py --precisa  -> sai com código 0 se está na hora de um vídeo (usado pelo GitHub Actions)
  python tiktok_bot.py --agenda   -> só faz o vídeo se for um dos horários e ainda não tiver feito
  python tiktok_bot.py --teste    -> faz o vídeo (midia/tiktok.mp4) sem postar nada

Horários: TIKTOK_HORARIOS (padrão "7,12,19,21", horário de Brasília). Roda junto com o "Postar oferta",
que o cron-job.org já dispara a cada 30 min: nenhum agendamento novo pra configurar.

Para onde vai o vídeo:
  - TikTok (se o app estiver configurado e a conta conectada com /tiktok no Telegram)
  - seu privado no Telegram, sempre (cópia + aviso)
  - Instagram Reels da conta de achadinhos, se TIKTOK_NO_INSTAGRAM=1
O produto do vídeo também entra na fila do grupo do Telegram, onde fica o link.
"""
import os, random, sys, time
from datetime import datetime

import bot, mercado, video, video_nativo as vn

PASTA = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(PASTA, "midia", "tiktok.mp4")

# ganchos testados e trocados pelo robô conforme as visualizações (o índice é o que ele aprende)
GANCHOS = ["Parei de sofrer\ndepois disso", "Não acredito que\nisso existe", "Todo mundo precisa\ndisso em casa",
           "Achei o achadinho\nmais útil do mês", "Comprei e não me\narrependo", "Isso aqui tá\nbarato demais",
           "O produto que tá\nbombando agora", "Melhor coisa que\ncomprei esse ano"]
REACOES = ["Tá de graça!", "Corre que acaba!", "Menor preço que já vi", "Achado do dia", "Vale cada centavo"]
HASHTAGS = {"placas": "#pcgamer #placadevideo", "processadores": "#pcgamer", "armazenamento": "#ssd #pcgamer",
            "perifericos": "#setupgamer #pcgamer", "monitores": "#setupgamer #monitor", "setup": "#setup #gamer",
            "eletronicos": "#tecnologia #gadgets", "casa": "#casa #utilidades #organizacao", "moda": "#moda #look",
            "consoles": "#games #gamer", "notebooks": "#notebook #tecnologia"}


def horarios():
    return [int(h) for h in (os.environ.get("TIKTOK_HORARIOS") or "7,12,19,21").split(",") if h.strip()]


def vaga_agora(estado):
    """Hora cheia de um dos horários e ainda sem vídeo nela hoje?"""
    agora = datetime.now(bot.FUSO)
    if agora.hour not in horarios():
        return False
    chave = agora.strftime("%Y-%m-%d ") + str(agora.hour)
    return chave not in (estado.get("tiktok") or {}).get("feitos", [])


def marcar_feito(estado):
    agora = datetime.now(bot.FUSO)
    tk = estado.setdefault("tiktok", {})
    tk["feitos"] = (tk.get("feitos", []) + [agora.strftime("%Y-%m-%d ") + str(agora.hour)])[-60:]


def nome_que_cabe(titulo, largura=900):
    """Nome curto que cabe numa linha da tela (sem cortar palavra no meio)."""
    from PIL import Image, ImageDraw
    d, f = ImageDraw.Draw(Image.new("RGB", (1, 1))), video.fonte("extra", 60)
    palavras = vn.nome_curto(titulo).split()
    while len(palavras) > 2 and d.textlength(" ".join(palavras), font=f) > largura:
        palavras.pop()
        while len(palavras) > 1 and palavras[-1].lower() in vn.LIGACOES:
            palavras.pop()
    return " ".join(palavras)


def fazer_video(c, gancho_txt, rnd):
    o = {"titulo": nome_que_cabe(c["titulo"]), "preco_por": f"{c['preco']:.2f}".replace(".", ","),
         "preco_de": f"{c['preco_de']:.2f}".replace(".", ",") if c["preco_de"] else ""}
    try:
        foto = video.baixar_imagem(c["imagem"])
    except Exception as e:
        print("sem foto:", e)
        foto = None
    sem = vn.cena_produto(o, foto, rnd, False)
    com = vn.cena_produto(o, foto, rnd, True)
    planos = [(vn.gancho(foto, gancho_txt), 1.7, 1.06), (sem, 1.3, 1.10), (com, 2.4, 1.06),
              (vn.cena_reacao(com, rnd.choice(REACOES)), 1.2, 1.03), (vn.final(), 2.0, 1.04)]
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    vn.montar(planos, SAIDA)
    return SAIDA


def legenda(c, gancho_txt):
    nome = nome_que_cabe(c["titulo"])
    preco = bot.reais(c["preco"])
    off = f" ({c['desconto']}% OFF)" if c.get("desconto") else ""
    loja = {"shopee": "na Shopee", "ml": "no Mercado Livre", "amazon": "na Amazon", "kabum": "na KaBuM!"}.get(c["loja"], "")
    tag_loja = "#" + loja.split(" ", 1)[-1].lower().replace(" ", "").replace("!", "") if loja else ""
    tags = " ".join(dict.fromkeys(f"#publi #achadinhos #ofertas {tag_loja} {HASHTAGS.get(c.get('cat'), '#utilidades')}".split()))
    return (f"{gancho_txt.replace(chr(10), ' ')} 😱\n{nome} por {preco}{off} {loja}\n\n"
            "🔗 Link no grupo de ofertas (link na bio). Preço pode mudar a qualquer momento.\n" + tags)


def entrar_na_fila(c):
    """Coloca o produto do vídeo na fila do grupo (é lá que a pessoa acha o link)."""
    ofertas = bot.ler_ofertas()
    if any(o.get("link_afiliado") == c["link"] for o in ofertas):
        return
    ofertas.append({"categoria": "", "titulo": c["titulo"], "preco_de": f"{c['preco_de']:.2f}".replace(".", ",") if c["preco_de"] else "",
                    "preco_por": f"{c['preco']:.2f}".replace(".", ","), "cupom": "", "link_afiliado": c["link"],
                    "imagem_url": c["imagem"], "enviado_em": "", "ml_id": c["pid"] if str(c["pid"]).startswith(("shp_", "MLB")) else ""})
    bot.salvar_ofertas(ofertas)


def rodar(teste=False):
    bot.carregar_env()
    estado = bot.ler_estado()
    mercado.atualizar_metricas(estado)
    rnd = random.Random()
    c = mercado.escolher(estado, rnd)
    if not c:
        print("Nenhum produto bom agora; sem vídeo.")
        bot.salvar_estado(estado)
        return
    gi = mercado.escolher_gancho(estado, GANCHOS, rnd)
    print(f"Produto: {c['titulo'][:70]} | {bot.reais(c['preco'])} | comissão ~{bot.reais(c['preco'] * c['taxa'])} | cat {c['cat']}")
    caminho = fazer_video(c, GANCHOS[gi], rnd)
    texto = legenda(c, GANCHOS[gi])
    print(texto)
    if teste:
        return
    tk = estado.setdefault("tiktok", {})
    post = {"quando": time.time(), "cat": c["cat"], "gancho": gi, "pid": c["pid"], "titulo": c["titulo"][:80]}
    aviso = "🎬 Vídeo do TikTok de agora"
    import tiktok_api
    if tiktok_api.conectado(estado):
        try:
            pid, modo = tiktok_api.publicar(estado, caminho, texto)
            post["publish_id"] = pid
            aviso = ("📥 Vídeo na caixa de entrada do TikTok: abra o app, toque em Publicar (e marque o produto, se tiver)."
                     if modo == "rascunho" else "✅ Publicado no TikTok sozinho.")
        except Exception as e:
            aviso = f"⚠️ Não consegui mandar pro TikTok ({e}). Segue o vídeo pra postar na mão."
    else:
        aviso = "ℹ️ TikTok ainda não conectado: segue o vídeo pra postar na mão (mande /tiktok aqui pra conectar)."
    if os.environ.get("TIKTOK_NO_INSTAGRAM") == "1":
        try:
            import publicar
            if publicar.instagram_configurado("ACHADINHOS"):
                publicar.publicar_reel(estado, "ACHADINHOS", caminho, texto)
        except Exception as e:
            print("Instagram:", e)
    tk["posts"] = (tk.get("posts", []) + [post])[-300:]
    tk.setdefault("usados", {})[c["pid"]] = time.time()
    marcar_feito(estado)
    entrar_na_fila(c)
    bot.salvar_estado(estado)
    dono = os.environ.get("TELEGRAM_DONO") or estado.get("dono")
    if dono:
        try:
            import publicar
            publicar.enviar_video_telegram(caminho, f"{aviso}\n\n{texto}", dono)
        except Exception as e:
            print("Telegram:", e)


def main():
    args = sys.argv[1:]
    if "--precisa" in args:
        bot.carregar_env()
        sys.exit(0 if vaga_agora(bot.ler_estado()) else 1)
    if "--agenda" in args:
        bot.carregar_env()
        if not vaga_agora(bot.ler_estado()):
            print("Fora do horário de vídeo.")
            return
    rodar(teste="--teste" in args)


if __name__ == "__main__":
    main()
