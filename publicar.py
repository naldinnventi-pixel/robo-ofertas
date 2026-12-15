"""
Entrega dos vídeos prontos:
  - Telegram: manda o vídeo no SEU privado (para você compartilhar no TikTok / story com 2 toques)
  - Instagram: publica como Reels pela API oficial da Meta (quando estiver configurada)

Configuração do Instagram (Secrets do GitHub), por conta:
  META_APP_ID, META_APP_SECRET        -> do app criado em developers.facebook.com
  IG_TOKEN_RATTECH / IG_TOKEN_ACHADINHOS -> token gerado no Graph API Explorer (vale 1h;
                                         na 1ª rodada o robô troca por um que não expira)
  IG_USUARIO_RATTECH / IG_USUARIO_ACHADINHOS -> o @ da conta, sem @ (ex: rattech.br)
"""

import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

GRAPH = "https://graph.facebook.com/v21.0"


# ---------------------------------------------------------------- Telegram
def enviar_video_telegram(caminho, legenda, chat_id):
    token = os.environ["TELEGRAM_TOKEN"]
    limite = "----robo" + uuid.uuid4().hex
    partes = []

    def campo(nome, valor):
        partes.append(f"--{limite}\r\nContent-Disposition: form-data; name=\"{nome}\"\r\n\r\n{valor}\r\n".encode())

    campo("chat_id", str(chat_id))
    campo("caption", legenda[:1024])
    campo("supports_streaming", "true")
    nome = os.path.basename(caminho)
    partes.append((f"--{limite}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"{nome}\"\r\n"
                   f"Content-Type: {mimetypes.guess_type(nome)[0] or 'video/mp4'}\r\n\r\n").encode())
    partes.append(open(caminho, "rb").read())
    partes.append(f"\r\n--{limite}--\r\n".encode())
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendVideo", data=b"".join(partes),
                                 headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        resp = json.load(r)
    if not resp.get("ok"):
        raise RuntimeError(resp)
    print("Vídeo enviado no Telegram")


def enviar_texto_telegram(texto, chat_id):
    token = os.environ["TELEGRAM_TOKEN"]
    dados = urllib.parse.urlencode({"chat_id": chat_id, "text": texto}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=dados, timeout=30).read()


# ---------------------------------------------------------------- Instagram (Meta Graph API)
def _get(url, params):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        return json.load(r)


def _post(url, params, headers=None, corpo=None):
    if corpo is None:
        corpo = urllib.parse.urlencode(params).encode()
    elif params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=corpo, headers=headers or {}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Meta respondeu {e.code}: {e.read()[:500]!r}")


def instagram_configurado(conta):
    return bool(os.environ.get("META_APP_ID") and os.environ.get(f"IG_USUARIO_{conta}"))


def conta_instagram(estado, conta):
    """
    Devolve {"ig_id", "token"} da conta (RATTECH ou ACHADINHOS).
    Na primeira vez troca o token curto do Graph API Explorer por um token de Página que não expira.
    """
    salvo = estado.setdefault("instagram", {}).get(conta)
    if salvo and salvo.get("token") and salvo.get("ig_id"):
        return salvo
    curto = os.environ.get(f"IG_TOKEN_{conta}")
    usuario = os.environ.get(f"IG_USUARIO_{conta}", "").lstrip("@").lower()
    if not curto:
        raise RuntimeError(f"Falta o secret IG_TOKEN_{conta}")
    longo = _get(f"{GRAPH}/oauth/access_token", {
        "grant_type": "fb_exchange_token", "client_id": os.environ["META_APP_ID"],
        "client_secret": os.environ["META_APP_SECRET"], "fb_exchange_token": curto})["access_token"]
    paginas = _get(f"{GRAPH}/me/accounts", {
        "fields": "name,access_token,instagram_business_account{id,username}", "access_token": longo})
    for p in paginas.get("data", []):
        ig = p.get("instagram_business_account") or {}
        if ig.get("username", "").lower() == usuario:
            estado["instagram"][conta] = {"ig_id": ig["id"], "token": p["access_token"], "pagina": p["name"]}
            print(f"Instagram @{usuario} conectado pela página {p['name']}")
            return estado["instagram"][conta]
    achadas = [(p.get("instagram_business_account") or {}).get("username") for p in paginas.get("data", [])]
    raise RuntimeError(f"Não achei @{usuario} ligado às suas Páginas do Facebook. Encontrei: {achadas}")


def publicar_reel(estado, conta, caminho_video, legenda):
    """Publica o vídeo como Reels (upload do arquivo direto, sem precisar hospedar em lugar nenhum)."""
    c = conta_instagram(estado, conta)
    token, ig_id = c["token"], c["ig_id"]
    container = _post(f"{GRAPH}/{ig_id}/media", {
        "media_type": "REELS", "upload_type": "resumable", "caption": legenda[:2200],
        "share_to_feed": "true", "access_token": token})
    cid = container["id"]
    tamanho = os.path.getsize(caminho_video)
    _post(container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{cid}", None, headers={
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(tamanho)},
        corpo=open(caminho_video, "rb").read())
    for _ in range(40):  # espera a Meta processar o vídeo (até ~6 min)
        status = _get(f"{GRAPH}/{cid}", {"fields": "status_code,status", "access_token": token})
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") == "ERROR":
            raise RuntimeError(f"Meta recusou o vídeo: {status}")
        time.sleep(10)
    else:
        raise RuntimeError("A Meta demorou demais para processar o vídeo")
    pub = _post(f"{GRAPH}/{ig_id}/media_publish", {"creation_id": cid, "access_token": token})
    print(f"Reel publicado no Instagram ({conta}): {pub.get('id')}")
    return pub.get("id")
