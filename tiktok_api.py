"""TikTok pela API OFICIAL (Content Posting API + Display API). Sem robô de clique, sem risco de banimento.

Secrets (GitHub → Settings → Secrets → Actions):
  TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET  do app criado em developers.tiktok.com
  TIKTOK_REDIRECT   (opcional) o mesmo "Redirect URI" cadastrado no app. Padrão: https://www.google.com/
  TIKTOK_MODO       "rascunho" (padrão): o vídeo cai na caixa de entrada do TikTok e você só toca em Publicar
                    (é aí que dá pra marcar o produto do TikTok Shop).
                    "direto": publica sozinho. Só fica público depois que o TikTok aprovar o app (auditoria);
                    antes disso o TikTok deixa o vídeo como privado.

Conectar a conta (uma vez só): mande /tiktok no privado do robô no Telegram, abra o link, entre na conta
que vai postar e autorize. Você cai numa página do Google: copie o endereço inteiro e mande pro robô.
"""
import json, os, time, urllib.parse, urllib.request

API = "https://open.tiktokapis.com"
ESCOPOS = "user.info.basic,video.upload,video.publish,video.list"


def configurado():
    return bool(os.environ.get("TIKTOK_CLIENT_KEY") and os.environ.get("TIKTOK_CLIENT_SECRET"))


def conectado(estado):
    return configurado() and bool((estado.get("tiktok") or {}).get("refresh"))


def _redirect():
    return (os.environ.get("TIKTOK_REDIRECT") or "").strip() or "https://www.google.com/"  # secret vazio = padrão


def _req(metodo, url, corpo=None, token=None, form=False, headers=None, timeout=60):
    h = dict(headers or {})
    if token:
        h["Authorization"] = f"Bearer {token}"
    dados = None
    if corpo is not None and form:
        dados = urllib.parse.urlencode(corpo).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    elif corpo is not None and isinstance(corpo, (bytes, bytearray)):
        dados = bytes(corpo)
    elif corpo is not None:
        dados = json.dumps(corpo).encode()
        h["Content-Type"] = "application/json; charset=UTF-8"
    req = urllib.request.Request(url, data=dados, method=metodo, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode() or "{}"
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="ignore")
        try:
            j = json.loads(txt)
        except ValueError:
            raise RuntimeError(f"TikTok HTTP {e.code}: {txt[:300]}")
        raise RuntimeError(f"TikTok HTTP {e.code}: {j.get('error')} {j.get('error_description') or ''}")
    try:
        j = json.loads(txt) if txt.strip() else {}
    except ValueError:
        j = {}
    if not isinstance(j, dict):  # algumas respostas do TikTok vêm como "null"
        j = {}
    err = j.get("error")
    if isinstance(err, dict) and err.get("code") not in (None, "ok"):
        raise RuntimeError(f"TikTok: {err.get('code')} {err.get('message')}")
    if isinstance(err, str) and err:
        raise RuntimeError(f"TikTok: {err} {j.get('error_description') or ''}")
    return j


# ---------------- conexão da conta ----------------
def link_autorizacao():
    q = {"client_key": os.environ["TIKTOK_CLIENT_KEY"], "scope": ESCOPOS, "response_type": "code",
         "redirect_uri": _redirect(), "state": "rattech"}
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(q)


def _guardar(estado, r):
    tk = estado.setdefault("tiktok", {})
    tk["access"] = r["access_token"]
    tk["refresh"] = r.get("refresh_token") or tk.get("refresh")
    tk["open_id"] = r.get("open_id") or tk.get("open_id")
    tk["expira"] = time.time() + int(r.get("expires_in", 86400)) - 300
    tk["escopos"] = r.get("scope", tk.get("escopos", ""))


def trocar_codigo(estado, codigo):
    r = _req("POST", f"{API}/v2/oauth/token/", {
        "client_key": os.environ["TIKTOK_CLIENT_KEY"], "client_secret": os.environ["TIKTOK_CLIENT_SECRET"],
        "code": codigo, "grant_type": "authorization_code", "redirect_uri": _redirect()}, form=True)
    _guardar(estado, r)


def token(estado):
    tk = estado.get("tiktok") or {}
    if tk.get("access") and tk.get("expira", 0) > time.time():
        return tk["access"]
    if not tk.get("refresh"):
        raise RuntimeError("TikTok não conectado: mande /tiktok no privado do robô")
    r = _req("POST", f"{API}/v2/oauth/token/", {
        "client_key": os.environ["TIKTOK_CLIENT_KEY"], "client_secret": os.environ["TIKTOK_CLIENT_SECRET"],
        "grant_type": "refresh_token", "refresh_token": tk["refresh"]}, form=True)
    _guardar(estado, r)  # o refresh do TikTok dura 1 ano e é renovado a cada uso
    return estado["tiktok"]["access"]


def comando_telegram(texto, estado):
    """Resposta para o dono no Telegram: /tiktok (manda o link) ou o endereço com ?code= (conecta)."""
    if not configurado():
        return ("⚙️ Falta criar o app do TikTok e pôr TIKTOK_CLIENT_KEY e TIKTOK_CLIENT_SECRET nos secrets do GitHub.")
    if "code=" in texto:
        url = texto.strip().split()[-1]
        codigo = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("code", [""])[0]
        try:
            trocar_codigo(estado, codigo)
        except Exception as e:
            return f"❌ Não conectou ({e}). Mande /tiktok de novo e use o link novo (o código vale poucos minutos)."
        try:
            nome = usuario(estado)
        except Exception as e:  # o nome é só enfeite: a conexão já foi feita
            print("TikTok: não li o nome da conta:", e)
            nome = "sua conta"
        return f"✅ TikTok conectado: {nome}. Os vídeos automáticos vão para essa conta."
    return ("1) Abra este link e entre na conta do TikTok que vai postar:\n" + link_autorizacao() +
            "\n\n2) Autorize. Vai abrir uma página do Google: copie o ENDEREÇO inteiro dela e mande aqui.")


def usuario(estado):
    r = _req("GET", f"{API}/v2/user/info/?fields=open_id,display_name", token=token(estado))  # só o escopo básico
    u = (r.get("data") or {}).get("user") or {}
    return u.get("display_name") or "sua conta"


# ---------------- publicar ----------------
def _subir(url_upload, caminho):
    """Manda o arquivo pro endereço que o TikTok deu. A resposta não é JSON: só o código HTTP importa."""
    tam = os.path.getsize(caminho)
    req = urllib.request.Request(url_upload, data=open(caminho, "rb").read(), method="PUT", headers={
        "Content-Type": "video/mp4", "Content-Range": f"bytes 0-{tam - 1}/{tam}", "Content-Length": str(tam)})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            if r.status not in (200, 201, 204, 206):
                raise RuntimeError(f"upload do vídeo: HTTP {r.status}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"upload do vídeo: HTTP {e.code} {e.read().decode(errors='ignore')[:200]}")


def publicar(estado, caminho, legenda, modo=None):
    """Envia o vídeo. Devolve (publish_id, modo_usado)."""
    modo = modo or os.environ.get("TIKTOK_MODO") or "rascunho"
    tk = token(estado)
    tam = os.path.getsize(caminho)
    fonte = {"source": "FILE_UPLOAD", "video_size": tam, "chunk_size": tam, "total_chunk_count": 1}
    if modo == "direto":
        info = _req("POST", f"{API}/v2/post/publish/creator_info/query/", {}, token=tk).get("data", {})
        opcoes = info.get("privacy_level_options") or ["SELF_ONLY"]
        priv = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in opcoes else opcoes[0]
        corpo = {"post_info": {"title": legenda[:2200], "privacy_level": priv, "disable_duet": False,
                               "disable_comment": False, "disable_stitch": False,
                               # divulgação de produto de terceiros = "conteúdo de marca" (o TikTok exige que seja público)
                               "brand_content_toggle": priv != "SELF_ONLY", "brand_organic_toggle": False},
                 "source_info": fonte}
        r = _req("POST", f"{API}/v2/post/publish/video/init/", corpo, token=tk)
    else:
        r = _req("POST", f"{API}/v2/post/publish/inbox/video/init/", {"source_info": fonte}, token=tk)
    d = r.get("data") or {}
    if not d.get("upload_url"):
        raise RuntimeError(f"o TikTok não devolveu o endereço de envio: {str(r)[:200]}")
    _subir(d["upload_url"], caminho)
    return d["publish_id"], modo


def status(estado, publish_id):
    r = _req("POST", f"{API}/v2/post/publish/status/fetch/", {"publish_id": publish_id}, token=token(estado))
    return r.get("data", {})


def meus_videos(estado, quantos=20):
    """Vídeos recentes da conta com visualizações/curtidas (pra o robô aprender o que funciona)."""
    campos = "id,title,create_time,view_count,like_count,comment_count,share_count"
    r = _req("POST", f"{API}/v2/video/list/?fields={campos}", {"max_count": quantos}, token=token(estado))
    return (r.get("data") or {}).get("videos") or []
