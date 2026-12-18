"""Worker isolado: simulação padrão e APIs oficiais (sem navegador ou serviços pagos)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ratec_queue import target, utc


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Transport:
    """Nunca seguir redirect nem expor corpo de erro/URL com credencial no estado."""
    def __init__(self):
        self.opener = build_opener(NoRedirect())

    def request(self, method, url, headers=None, data=None):
        with self.opener.open(Request(url, data=data, headers=headers or {}, method=method), timeout=120) as r:
            raw = r.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError("resposta muito grande")
            return r.headers, raw


def payload(transport, method, url, headers=None, data=None):
    h, raw = transport.request(method, url, headers, data)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("resposta inesperada")
    if value.get("error") and value["error"].get("code") != "ok":
        raise ValueError("erro remoto")
    return h, value


def safe_url(url, host):
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc != host or u.fragment:
        raise ValueError("URL de upload inesperada")
    return url


def remote_id(value):
    if not isinstance(value, (str, int)) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", str(value)):
        raise ValueError("identificador remoto inválido")
    return str(value)


def form(data):
    return urlencode(data).encode()


def as_json(data):
    return json.dumps(data, ensure_ascii=False).encode()


def config(job, env):
    p, a = job["platform"], job["account"]
    allowed = set()
    for val in env.get("RATEC_LIVE_TARGETS", "").split(","):
        try:
            allowed.add(target(val.strip()))
        except ValueError:
            pass
    if (p, a) not in allowed:
        return None, "target_not_enabled"
    prefix = f"RATEC_{p.upper()}_{a}_"
    token = env.get(prefix + "TOKEN", "")
    if not token or any(c.isspace() for c in token):
        return None, "missing_token"
    if p in ("telegram", "instagram", "facebook") and job["privacy"] != "public":
        return None, "public_delivery_not_authorized"
    c = {"token": token}
    if p == "telegram":
        c["id"] = env.get(prefix + "CHAT_ID", "")
        if not re.fullmatch(r"-?\d+|@[A-Za-z0-9_]{5,}", c["id"]):
            return None, "missing_chat_id"
        if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
            return None, "invalid_bot_token"
        if len(job["caption"]) > 1024:
            return None, "telegram_caption_too_long"
    if p in ("instagram", "facebook"):
        c["id"] = env.get(prefix + "ID", "")
        c["version"] = env.get("RATEC_META_GRAPH_VERSION", "")
        if not re.fullmatch(r"\d+", c["id"]) or not re.fullmatch(r"v\d+\.\d+", c["version"]):
            return None, "missing_meta_id_or_version"
    return c, None


class Publisher:
    def __init__(self, transport=None, sleep=time.sleep):
        self.transport = transport or Transport()
        self.sleep = sleep

    def send(self, job, config, video):
        p = job["platform"]
        token = config["token"]
        bearer = {"Authorization": "Bearer " + token}
        t = self.transport
        rid = None
        try:
            if p == "telegram":
                boundary = "ratec-" + uuid.uuid4().hex
                parts = []
                for key, val in {"chat_id": config["id"], "caption": job["caption"],
                                 "disable_notification": "true", "supports_streaming": "true"}.items():
                    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{val}\r\n'.encode())
                parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="video"; filename="ratec.mp4"\r\nContent-Type: video/mp4\r\n\r\n'.encode(),
                              video, f"\r\n--{boundary}--\r\n".encode()])
                _, data = payload(t, "POST", f"https://api.telegram.org/bot{token}/sendVideo",
                                  {"Content-Type": "multipart/form-data; boundary=" + boundary}, b"".join(parts))
                if not data.get("ok"):
                    raise ValueError("telegram")
                return "published", "telegram_silent", remote_id(data["result"]["message_id"])
            if p == "tiktok":
                _, data = payload(t, "POST", "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
                                  {**bearer, "Content-Type": "application/json; charset=UTF-8"},
                                  as_json({"source_info": {"source": "FILE_UPLOAD", "video_size": len(video),
                                           "chunk_size": len(video), "total_chunk_count": 1}}))
                rid = remote_id(data["data"]["publish_id"])
                url = safe_url(data["data"]["upload_url"], "open-upload.tiktokapis.com")
                t.request("PUT", url, {"Content-Type": "video/mp4", "Content-Range": f"bytes 0-{len(video)-1}/{len(video)}"}, video)
                return "submitted", "tiktok_inbox_draft", rid
            if p == "youtube":
                h, _ = t.request("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                                 {**bearer, "Content-Type": "application/json; charset=UTF-8",
                                  "X-Upload-Content-Length": str(len(video)), "X-Upload-Content-Type": "video/mp4"},
                                 as_json({"snippet": {"title": job["title"], "description": job["caption"], "categoryId": "28"},
                                          "status": {"privacyStatus": job["privacy"], "selfDeclaredMadeForKids": bool(job["made_for_kids"])}}))
                url = safe_url(h.get("Location") or h.get("location") or "", "www.googleapis.com")
                _, data = payload(t, "PUT", url, {**bearer, "Content-Type": "video/mp4"}, video)
                return "submitted", "youtube_upload_received", remote_id(data["id"])
            graph = f'https://graph.facebook.com/{config["version"]}'
            account = config["id"]
            oauth = {"Authorization": "OAuth " + token}
            def post(path, params):
                return payload(t, "POST", graph + path,
                               {**bearer, "Content-Type": "application/x-www-form-urlencoded"}, form(params))[1]
            if p == "instagram":
                data = post(f"/{account}/media", {"media_type": "REELS", "upload_type": "resumable",
                            "caption": job["caption"], "share_to_feed": "true"})
                rid = remote_id(data["id"])
                url = safe_url(data["uri"], "rupload.facebook.com")
                _, _ = payload(t, "POST", url, {**oauth, "offset": "0", "file_size": str(len(video)),
                               "Content-Type": "application/octet-stream"}, video)
                for _ in range(20):
                    _, status = payload(t, "GET", graph + "/" + rid + "?fields=status_code", bearer)
                    if status.get("status_code") == "FINISHED":
                        break
                    if status.get("status_code") in ("ERROR", "EXPIRED"):
                        raise ValueError("container falhou")
                    self.sleep(10)
                else:
                    raise ValueError("container pendente")
                data = post(f"/{account}/media_publish", {"creation_id": rid})
                return "published", "instagram_media_published", remote_id(data["id"])
            if p == "facebook":
                data = post(f"/{account}/video_reels", {"upload_phase": "start"})
                rid = remote_id(data["video_id"])
                url = safe_url(data["upload_url"], "rupload.facebook.com")
                payload(t, "POST", url, {**oauth, "offset": "0", "file_size": str(len(video)),
                                        "Content-Type": "application/octet-stream"}, video)
                data = post(f"/{account}/video_reels", {"upload_phase": "finish", "video_id": rid,
                            "video_state": "PUBLISHED", "title": job["title"], "description": job["caption"]})
                if data.get("success") is not True:
                    raise ValueError("facebook finish")
                return "submitted", "facebook_processing", rid
            raise ValueError("plataforma desconhecida")
        except Exception:
            # Um timeout pode ocorrer depois do aceite remoto. Nunca reenvie cegamente.
            return "needs_review", "remote_result_uncertain", rid


def run_due(queue, *, live=False, env=None, publisher=None, now=None, limit=20, verifier=None):
    env = os.environ if env is None else env
    publisher = publisher or Publisher()
    results = []
    for candidate in queue.due(now, limit):
        if not live:
            results.append({"id": candidate["id"], "state": "dry_run", "platform": candidate["platform"]})
            continue
        job = queue.claim(candidate["id"], now)
        if not job:
            continue
        expiry = queue.offer_expiry(job["id"])
        c, reason = config(job, env)
        if expiry and expiry <= utc(now):
            state, detail, rid = "blocked", "offer_expired", None
        elif reason:
            state, detail, rid = "blocked", reason, None
        else:
            try:
                video = queue.video(job).read_bytes()
                if hashlib.sha256(video).hexdigest() != job["digest"]:
                    raise ValueError("mídia alterada")
                if (job["platform"] == "telegram" and len(video) > 50_000_000 or
                        job["platform"] == "tiktok" and len(video) > 64_000_000):
                    raise ValueError("limite de tamanho")
            except (OSError, ValueError):
                state, detail, rid = "blocked", "invalid_media", None
            else:
                record = queue.offer_verification(job["id"])
                verified, verify_reason = True, None
                if record is not None:
                    if verifier is None:
                        from ratec_verify import recheck
                        verifier = recheck
                    try:
                        verified, verify_reason = verifier(record,env)
                    except Exception:
                        verified, verify_reason = False, "verification_unavailable"
                if expiry and expiry <= utc(now):
                    state, detail, rid = "blocked", "offer_expired", None
                elif not verified:
                    # Reasons are stable codes; never persist arbitrary exceptions.
                    reason = verify_reason if verify_reason in (
                        "price_changed", "reference_price_changed", "missing_ml_token",
                        "missing_shopee_credentials", "product_identity_mismatch","title_changed",
                        "inactive_or_not_new","stock_not_confirmed","currency_mismatch",
                        "ambiguous_variations","ambiguous_price_range","product_link_mismatch",
                        "shopee_product_not_found","shopee_api_error","verification_mismatch"
                    ) else "verification_unavailable"
                    state, detail, rid = "blocked", reason, None
                else:
                    state, detail, rid = publisher.send(job, c, video)
        queue.complete(job["id"], state, detail, rid)
        results.append({"id": job["id"], "state": state, "platform": job["platform"], "detail": detail})
    return results
