"""Central de atendimento isolada RATEC. Servidor local e adaptadores Meta Cloud API."""
import argparse
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from cryptography.fernet import Fernet
from ratec_support_kb import triage

DATA = Path(__file__).resolve().parent / "ratec-data" / "support"
LIMIT = 256 * 1024
BR = timezone(timedelta(hours=-3))
ID_RE = re.compile(r"^[0-9]+$")
TICKET_RE = re.compile(r"^[a-f0-9]{20}$")
MAX_TEXT = 5000
CONFIG = "local-config.json"


def now():
    return int(time.time())


def stamp(value):
    return datetime.fromtimestamp(value, BR).strftime("%d/%m/%Y %H:%M:%S (Brasília, UTC-3)")


def clean(value, limit=MAX_TEXT):
    return value.strip()[:limit] if isinstance(value, str) else ""


def is_sig_valid(secret, raw, signature):
    if not secret or not signature:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())


def event_time(value, milliseconds=False):
    try:
        t = int(value) // (1000 if milliseconds else 1)
        return t if 0 < t <= now() + 120 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


SITE_INTAKE_HEADER = "RATTECH | Atendimento pelo site"
SITE_CATEGORIES = {"Assistência técnica / computador", "Sistema, site ou aplicativo",
                   "Internet, rede ou Wi-Fi", "Automatizar um processo", "Outro serviço ou dúvida"}
SITE_URGENCIES = {"Sem urgência / prazo a combinar", "Nos próximos dias", "Atenção o quanto antes"}


def site_intake(body):
    """Recognize a structured customer draft, never an authentication or identity proof."""
    lines = body.splitlines()
    if len(lines) not in (5, 6) or lines[0] != SITE_INTAKE_HEADER:
        return None
    fields = {}
    for line in lines[1:]:
        key, sep, value = line.partition(": ")
        if not sep or key in fields:
            return None
        fields[key] = value.strip()
    if (set(fields) not in ({"Nome informado", "Serviço", "Prazo", "Descrição"},
                            {"Nome informado", "Serviço", "Contexto", "Prazo", "Descrição"}) or
            not 1 <= len(fields.get("Nome informado", "")) <= 100 or
            fields.get("Serviço") not in SITE_CATEGORIES or fields.get("Prazo") not in SITE_URGENCIES or
            not 10 <= len(fields.get("Descrição", "")) <= 750 or len(fields.get("Contexto", "")) > 140):
        return None
    return fields


def parse_events(payload, wa_account="", page_account=""):
    """Only explicitly configured business accounts; ignore echo/status events."""
    if not isinstance(payload, dict):
        return
    for entry in payload.get("entry", []):
        if payload.get("object") == "whatsapp_business_account" and wa_account:
            for change in entry.get("changes", []):
                v = change.get("value", {})
                if change.get("field") != "messages" or str(v.get("metadata", {}).get("phone_number_id", "")) != wa_account:
                    continue
                names = {str(c.get("wa_id")): clean(c.get("profile", {}).get("name"), 150)
                         for c in v.get("contacts", [])}
                for m in v.get("messages", []):
                    sender = str(m.get("from", ""))
                    mid = clean(m.get("id"), 512)
                    if not ID_RE.fullmatch(sender) or not mid:
                        continue
                    body = clean(m.get("text", {}).get("body")) if m.get("type") == "text" else "[Conteúdo não textual; solicitar descrição pelo formulário.]"
                    if body:
                        intake = site_intake(body) if m.get("type") == "text" else None
                        yield dict(channel="whatsapp", account=wa_account, sender=sender,
                                   event=mid, name=clean(intake["Nome informado"], 100) if intake else names.get(sender, ""),
                                   text=body, site_intake=bool(intake),
                                   occurred=event_time(m.get("timestamp")))
        elif payload.get("object") == "page" and page_account and str(entry.get("id", "")) == page_account:
            for m in entry.get("messaging", []):
                msg = m.get("message", {})
                sender = str(m.get("sender", {}).get("id", ""))
                mid = clean(msg.get("mid"), 512)
                if msg.get("is_echo") or sender == page_account or str(m.get("recipient", {}).get("id", "")) != page_account or not ID_RE.fullmatch(sender) or not mid:
                    continue
                body = clean(msg.get("text")) or ("[Conteúdo não textual; solicitar descrição pelo formulário.]" if msg.get("attachments") else "")
                if body:
                    yield dict(channel="facebook", account=page_account, sender=sender,
                               event=mid, name="", text=body, occurred=event_time(m.get("timestamp"), True))


class Store:
    def __init__(self, path, key):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.crypto = Fernet(key)
        self.index_key = hashlib.sha256(base64.urlsafe_b64decode(key) + b"ratec-support-index-v1").digest()
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tickets (
                  id TEXT PRIMARY KEY, conversation TEXT UNIQUE, ref TEXT UNIQUE,
                  created INTEGER, updated INTEGER, expires INTEGER, status TEXT, data BLOB);
                CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS alerts (
                  ticket TEXT PRIMARY KEY, revision INTEGER, state TEXT);
                CREATE TABLE IF NOT EXISTS outbox (
                  ticket TEXT PRIMARY KEY, state TEXT, occurred INTEGER, channel TEXT);
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def index(self, *parts):
        return hmac.new(self.index_key, json.dumps(parts).encode(), hashlib.sha256).hexdigest()

    def pack(self, value):
        return self.crypto.encrypt(json.dumps(value, ensure_ascii=False).encode())

    def unpack(self, value):
        return json.loads(self.crypto.decrypt(value))

    def _alert(self, db, ticket):
        db.execute("INSERT INTO alerts VALUES (?,1,'pending') ON CONFLICT(ticket) DO UPDATE SET revision=revision+1,state='pending'", (ticket,))

    def _update_description(self, data):
        data["report"] = triage("\n".join(data["descriptions"]))

    def _new(self, db, channel, name, contact, description, conversation=None, account="", occurred=0,
             intake=False):
        ticket, ref, t = secrets.token_hex(10), secrets.token_urlsafe(32), now()
        data = dict(channel=channel, name=name, contact=contact, account=account,
                    descriptions=[description], ref=ref)
        if intake:
            data["origin"] = "site_whatsapp"
        self._update_description(data)
        db.execute("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?)",
                   (ticket, conversation, self.index(ref), t, t, t + 7*86400, "novo", self.pack(data)))
        self._alert(db, ticket)
        if conversation and not intake:
            db.execute("INSERT INTO outbox VALUES (?,?,?,?)", (ticket, "pending", occurred, channel))
        return ticket

    def inbound(self, ev):
        event = self.index("event", ev["channel"], ev["account"], ev["event"])
        conv = self.index("conversation", ev["channel"], ev["account"], ev["sender"])
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("INSERT OR IGNORE INTO events VALUES (?)", (event,)).rowcount:
                return None
            old = db.execute("SELECT * FROM tickets WHERE conversation=?", (conv,)).fetchone()
            if old and old["status"] != "resolvido":
                data = self.unpack(old["data"])
                if ev.get("site_intake"):
                    data["origin"] = "site_whatsapp"
                    data["name"] = ev["name"]
                    db.execute("UPDATE outbox SET state='intake_received' WHERE ticket=? AND state='pending'", (old["id"],))
                elif ev["name"] and data.get("origin") != "site_whatsapp":
                    data["name"] = ev["name"]
                data["descriptions"] = (data["descriptions"] + [ev["text"]])[-25:]
                self._update_description(data)
                t = now()
                db.execute("UPDATE tickets SET data=?, updated=? WHERE id=?", (self.pack(data), t, old["id"]))
                # A new customer message refreshes the permitted response window, but not already sent messages.
                db.execute("UPDATE outbox SET occurred=MAX(occurred,?) WHERE ticket=? AND state='pending'",
                           (ev["occurred"], old["id"]))
                self._alert(db, old["id"])
                return old["id"]
            if old:
                db.execute("UPDATE tickets SET conversation=NULL WHERE id=?", (old["id"],))
            return self._new(db, ev["channel"], ev["name"], ev["sender"], ev["text"],
                             conv, ev["account"], ev["occurred"], ev.get("site_intake", False))

    def form(self, name, contact, description, ref=""):
        name, contact, description, ref = clean(name, 150), clean(contact, 200), clean(description), clean(ref, 100)
        if not name or len(description) < 5:
            raise ValueError("Informe seu nome e uma descrição de pelo menos 5 caracteres.")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not ref:
                return self._new(db, "site", name, contact, description)
            row = db.execute("SELECT * FROM tickets WHERE ref=? AND expires>=? AND status!='resolvido'",
                             (self.index(ref), now())).fetchone()
            if not row:
                raise ValueError("Link inválido ou expirado. Inicie um novo atendimento.")
            data = self.unpack(row["data"])
            data["name"] = name
            if contact:
                data["form_contact"] = contact
            data["descriptions"] = (data["descriptions"] + [description])[-25:]
            self._update_description(data)
            db.execute("UPDATE tickets SET data=?, updated=?, status='novo' WHERE id=?",
                       (self.pack(data), now(), row["id"]))
            self._alert(db, row["id"])
            return row["id"]

    def tickets(self, ticket=None):
        with self.db() as db:
            rows = db.execute("SELECT * FROM tickets WHERE id=?", (ticket,)).fetchall() if ticket else db.execute(
                "SELECT * FROM tickets ORDER BY updated DESC LIMIT 250").fetchall()
            return [dict(id=r["id"], created=r["created"], updated=r["updated"],
                         status=r["status"], **self.unpack(r["data"])) for r in rows]

    def resolve(self, ticket):
        with self.db() as db:
            db.execute("UPDATE tickets SET status='resolvido' WHERE id=?", (ticket,))
            db.execute("UPDATE outbox SET state='cancelled' WHERE ticket=? AND state='pending'", (ticket,))

    def alerts(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM alerts WHERE state='pending' LIMIT 50")]

    def claim_alert(self, ticket, revision):
        with self.db() as db:
            return bool(db.execute("UPDATE alerts SET state='sending' WHERE ticket=? AND revision=? AND state='pending'",
                                   (ticket, revision)).rowcount)

    def alert_outcome(self, ticket, revision, state):
        with self.db() as db:
            db.execute("UPDATE alerts SET state=? WHERE ticket=? AND revision=? AND state='sending'",
                       (state, ticket, revision))

    def pending(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM outbox WHERE state='pending' ORDER BY occurred LIMIT 50")]

    def claim(self, ticket):
        with self.db() as db:
            return bool(db.execute("UPDATE outbox SET state='sending' WHERE ticket=? AND state='pending'", (ticket,)).rowcount)

    def outcome(self, ticket, state):
        with self.db() as db:
            db.execute("UPDATE outbox SET state=? WHERE ticket=? AND state='sending'", (state, ticket))


def report(t):
    r = t["report"]
    rows = [
        "RATEC | Relatório de atendimento", "="*45,
        "Chamado: " + t["id"], "Cliente: " + (t["name"] or "Nome ainda não informado"),
        "Canal: " + t["channel"] + (" (formulário RATTECH, nome informado pelo cliente)" if t.get("origin") == "site_whatsapp" else ""), "Contato: " + (t.get("form_contact") or t["contact"] or "Não informado"),
        "Recebido: " + stamp(t["created"]), "Atualizado: " + stamp(t["updated"]),
        "Status: " + t["status"], "", "RELATO DO CLIENTE", *t["descriptions"],
        "", "TRIAGEM: " + r["category"], r["confidence"],
        "Base: " + r["version"], "", "PERGUNTAS A CONFIRMAR",
        *[f"{i}. {v}" for i, v in enumerate(r["questions"], 1)],
        "", "HIPÓTESES / PLANO DE AÇÃO A VALIDAR",
        *[f"{i}. {v}" for i, v in enumerate(r["actions"], 1)],
        "", "CUIDADOS: " + r["safety"], "", "OUTRAS CATEGORIAS PARA REVISÃO: " + (", ".join(r["other_categories"]) or "Nenhuma"),
        "", "RESPOSTA SUGERIDA AO CLIENTE (revisar antes de enviar)", r["draft"],
        "", "Conclusão: não é diagnóstico definitivo, orçamento ou compromisso de entrega."
    ]
    return "\n".join(rows)


def init_config(path):
    path.mkdir(parents=True, exist_ok=True)
    target = path / CONFIG
    data = dict(key=Fernet.generate_key().decode(), admin_password=secrets.token_urlsafe(24),
                verify_token=secrets.token_urlsafe(32), app_secret="", wa_account="", page_account="")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return target


def read_config(path):
    with (path / CONFIG).open(encoding="utf-8") as f:
        cfg = json.load(f)
    for k, env in [("app_secret", "RATEC_SUPPORT_META_APP_SECRET"), ("wa_account", "RATEC_SUPPORT_WA_PHONE_ID"),
                   ("page_account", "RATEC_SUPPORT_PAGE_ID"), ("verify_token", "RATEC_SUPPORT_VERIFY_TOKEN"),
                   ("admin_password", "RATEC_SUPPORT_ADMIN_PASSWORD"), ("key", "RATEC_SUPPORT_KEY")]:
        cfg[k] = os.environ.get(env, cfg.get(k, ""))
    if len(cfg["admin_password"]) < 20 or len(cfg["verify_token"]) < 20:
        raise ValueError("Configuração insegura: senhas e token devem ter pelo menos 20 caracteres.")
    for k in ("wa_account", "page_account"):
        if cfg[k] and not ID_RE.fullmatch(cfg[k]):
            raise ValueError("ID de conta inválido.")
    return cfg


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def public_origin(env):
    url = env.get("RATEC_SUPPORT_SITE_URL", "").rstrip("/")
    u = urlsplit(url)
    if (u.scheme != "https" or not u.hostname or "." not in u.hostname or
            u.hostname in ("localhost", "127.0.0.1") or u.username or u.password or u.query or u.fragment or u.path):
        raise ValueError("Informe a origem HTTPS pública homologada do site.")
    return url


def send_pending(store, cfg, env=None, transport=None):
    """Explicit one-shot sending. No repeat on ambiguous delivery; operator reviews."""
    env = os.environ if env is None else env
    if env.get("RATEC_SUPPORT_SEND_ENABLED") != "1":
        raise ValueError("Envio real desativado. Defina RATEC_SUPPORT_SEND_ENABLED=1 após homologação.")
    url = public_origin(env)
    mode = env.get("RATEC_SUPPORT_INTAKE_MODE", "private_form")
    if mode not in ("private_form", "whatsapp_handoff"):
        raise ValueError("Modo de formulário não reconhecido.")
    version = env.get("RATEC_SUPPORT_GRAPH_VERSION", "")
    if not re.fullmatch(r"v[0-9]+\.[0-9]+", version):
        raise ValueError("Configure a versão Graph API suportada pela sua conta.")
    result = {"sent": 0, "review": 0, "expired": 0, "missing": 0}
    for job in store.pending():
        t = store.tickets(job["ticket"])[0]
        channel = job["channel"]
        account = cfg["wa_account"] if channel == "whatsapp" else cfg["page_account"]
        token = env.get("RATEC_SUPPORT_WA_TOKEN" if channel == "whatsapp" else "RATEC_SUPPORT_PAGE_TOKEN", "")
        if not account or account != t["account"] or not ID_RE.fullmatch(account) or not token:
            result["missing"] += 1
            continue
        if not store.claim(t["id"]):
            continue
        if not 0 <= now() - job["occurred"] < 23*3600 + 50*60:
            store.outcome(t["id"], "expired")
            result["expired"] += 1
            continue
        # The static handoff site has no private form endpoint. Never leak a bearer ref to it.
        link = (url + "/atendimento/" if mode == "whatsapp_handoff" else
                url + "/atendimento?" + urlencode({"ref": t["ref"]}))
        message = ("Olá! Para agilizar seu atendimento RATTECH, informe seu nome e descreva o que precisa em: " +
                   link + " . Não informe senhas ou documentos.")
        if channel == "whatsapp":
            payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": t["contact"],
                       "type": "text", "text": {"preview_url": False, "body": message}}
        else:
            payload = {"recipient": {"id": t["contact"]}, "messaging_type": "RESPONSE", "message": {"text": message}}
        request = Request(f"https://graph.facebook.com/{version}/{account}/messages",
                          data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + token,
                          "Content-Type": "application/json"}, method="POST")
        try:
            if transport:
                transport(request)
            else:
                with build_opener(NoRedirect()).open(request, timeout=20) as response:
                    if not 200 <= response.status < 300:
                        raise RuntimeError("unexpected response")
                    reply = json.loads(response.read(65536))
                    if not (reply.get("messages") if channel == "whatsapp" else reply.get("message_id")):
                        raise RuntimeError("delivery not confirmed")
            store.outcome(t["id"], "sent")
            result["sent"] += 1
        except Exception:
            store.outcome(t["id"], "review")
            result["review"] += 1
    return result


def send_owner_alerts(store, env=None, transport=None):
    """Only a protocol and link, never customer PII in Telegram."""
    env = os.environ if env is None else env
    if env.get("RATEC_SUPPORT_OWNER_ALERTS_ENABLED") != "1":
        raise ValueError("Alertas privados desativados.")
    token = env.get("RATEC_SUPPORT_OWNER_BOT_TOKEN", "")
    chat = env.get("RATEC_SUPPORT_OWNER_CHAT_ID", "")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not ID_RE.fullmatch(chat):
        raise ValueError("Configure um bot e o ID de uma conversa privada autorizada.")
    if env.get("RATEC_SUPPORT_INTAKE_MODE") == "whatsapp_handoff":
        origin = public_origin({"RATEC_SUPPORT_SITE_URL": env.get("RATEC_SUPPORT_ADMIN_ORIGIN", "")})
    else:
        origin = public_origin(env)
    result = {"sent": 0, "review": 0}
    for j in store.alerts():
        ticket, rev = j["ticket"], j["revision"]
        if not store.claim_alert(ticket, rev):
            continue
        message = ("RATEC: chamado recebido ou atualizado. Protocolo: " + ticket +
                   ". Consulte o relatório protegido: " + origin + "/admin/" + ticket)
        request = Request("https://api.telegram.org/bot" + token + "/sendMessage",
                          data=json.dumps({"chat_id": chat, "text": message,
                                           "link_preview_options": {"is_disabled": True}}).encode(),
                          headers={"Content-Type": "application/json"}, method="POST")
        try:
            if transport:
                transport(request)
            else:
                with build_opener(NoRedirect()).open(request, timeout=20) as response:
                    if not json.loads(response.read(65536)).get("ok"):
                        raise RuntimeError("delivery not confirmed")
            store.alert_outcome(ticket, rev, "sent")
            result["sent"] += 1
        except Exception:
            store.alert_outcome(ticket, rev, "review")
            result["review"] += 1
    return result


def dispatch_loop(store, cfg, stop):
    # Enabled explicitly by the operator; no cost and no traffic in demo mode.
    while not stop.is_set():
        for enabled, fn in (("RATEC_SUPPORT_SEND_ENABLED", lambda: send_pending(store, cfg)),
                            ("RATEC_SUPPORT_OWNER_ALERTS_ENABLED", lambda: send_owner_alerts(store))):
            if os.environ.get(enabled) == "1":
                try:
                    fn()
                except (ValueError, OSError, sqlite3.Error):
                    # No tokens, customer data or request URLs in logs.
                    print("RATEC: despacho bloqueado; verifique configuração e conexão.", file=sys.stderr)
        stop.wait(30)


STYLE = """
:root{color-scheme:dark;--bg:#0b1018;--panel:#151e2c;--line:#304053;--text:#eef5ff;--muted:#aab8c9;--accent:#62ddc1}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px system-ui,sans-serif}
main{max-width:900px;margin:auto;padding:40px 20px}header{font-weight:800;letter-spacing:2px;color:var(--accent);margin-bottom:24px}
h1{font-size:clamp(26px,5vw,38px);margin:0 0 10px}p{line-height:1.6;color:var(--muted)}
section,form,pre{background:var(--panel);border:1px solid var(--line);padding:24px;border-radius:15px;margin-top:18px}
label{display:block;margin:15px 0 7px}input,textarea{width:100%;padding:12px;background:#0b1018;color:var(--text);border:1px solid var(--line);border-radius:8px;font:inherit}
textarea{min-height:140px;resize:vertical}input[type=checkbox]{width:auto;margin-right:8px}
button,.button{display:inline-block;border:0;background:var(--accent);color:#09281f;padding:12px 18px;font-weight:700;border-radius:8px;margin-top:14px;text-decoration:none;cursor:pointer}
a{color:var(--accent)}.ticket{display:block;border-bottom:1px solid var(--line);padding:13px 0;text-decoration:none}
small{color:var(--muted)}pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.6;font:15px system-ui}
"""
esc = lambda x: html.escape(str(x), quote=True)


def page(title, body):
    return ("<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)} | RATEC</title><style>{STYLE}</style></head>"
            f"<body><main><header>RATEC / ATENDIMENTO</header><h1>{esc(title)}</h1>{body}</main></body></html>")


class SupportServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, store, cfg):
        super().__init__(address, Handler)
        self.store, self.cfg = store, cfg
        self.rate, self.rate_lock = {}, threading.Lock()

    def limit(self, ip):
        with self.rate_lock:
            t = time.monotonic()
            if len(self.rate) > 2048:
                self.rate = {k: v for k, v in self.rate.items() if t-v[0] < 60}
                if len(self.rate) > 2048 and ip not in self.rate:
                    return False
            first, count = self.rate.get(ip, (t, 0))
            if t-first >= 60:
                first, count = t, 0
            self.rate[ip] = (first, count+1)
            return count < 12


class Handler(BaseHTTPRequestHandler):
    server_version = "RATEC"
    sys_version = ""
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        pass  # URLs and customer input are never written to logs.

    def respond(self, status, content, kind="text/html; charset=utf-8", extra=None):
        content = content.encode("utf-8") if isinstance(content, str) else content
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(content)

    def authorized(self):
        expected = "Basic " + base64.b64encode(("admin:" + self.server.cfg["admin_password"]).encode()).decode()
        if hmac.compare_digest(expected.encode(), self.headers.get("Authorization", "").encode()):
            return True
        self.respond(401, "Autenticação necessária", "text/plain; charset=utf-8",
                     {"WWW-Authenticate": 'Basic realm="RATEC", charset="UTF-8"'})
        return False

    def do_GET(self):
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if u.path == "/webhook":
            if (q.get("hub.mode") == ["subscribe"] and
                hmac.compare_digest(q.get("hub.verify_token", [""])[0].encode(), self.server.cfg["verify_token"].encode())
                and q.get("hub.challenge")):
                self.respond(200, q["hub.challenge"][0], "text/plain; charset=utf-8")
            else:
                self.respond(403, "Verificação negada", "text/plain; charset=utf-8")
        elif u.path in ("/", "/atendimento"):
            ref = esc(clean(q.get("ref", [""])[0], 100))
            self.respond(200, page("Como podemos ajudar?", f"""
<p>Descreva o serviço ou problema. Nossa equipe vai analisar seu chamado e entrar em contato.</p>
<form method='post' action='/atendimento'>
<input type='hidden' name='ref' value='{ref}'><label for='name'>Seu nome *</label><input id='name' name='name' maxlength='150' required>
<label for='contact'>Contato para retorno (opcional)</label><input id='contact' name='contact' maxlength='200'>
<label for='description'>O que aconteceu ou o que você deseja? *</label>
<textarea id='description' name='description' maxlength='5000' minlength='5' required placeholder='Ex.: notebook liga, mas não aparece imagem'></textarea>
<p><small>Os dados servem para realizar o atendimento. Não informe senhas, CPF, códigos de acesso ou documentos. O envio não confirma diagnóstico nem orçamento.</small></p>
<label><input type='checkbox' name='consent' value='yes' required> Concordo com o uso das informações para este atendimento.</label>
<button type='submit'>Enviar chamado</button></form>"""))
        elif u.path == "/admin" or u.path.startswith("/admin/"):
            if not self.authorized():
                return
            if u.path == "/admin":
                tickets = self.server.store.tickets()
                lines = "".join(f"<a class='ticket' href='/admin/{t['id']}'><b>{esc(t['name'] or 'Nome a confirmar')}</b> · {esc(t['report']['category'])}<br><small>{esc(t['channel'])} · {esc(stamp(t['updated']))} · {esc(t['status'])}</small></a>" for t in tickets)
                self.respond(200, page("Central de chamados", f"<p>{len(tickets)} chamados recentes — relatórios privados</p><section>{lines or 'Nenhum chamado recebido.'}</section>"))
                return
            ticket = u.path.rsplit("/", 1)[-1]
            entries = self.server.store.tickets(ticket) if TICKET_RE.fullmatch(ticket) else []
            if not entries:
                self.respond(404, page("Chamado não encontrado", ""))
                return
            t = entries[0]
            if q.get("format") == ["txt"]:
                self.respond(200, report(t), "text/plain; charset=utf-8",
                             {"Content-Disposition": f'attachment; filename="ratec-{ticket}.txt"'})
            else:
                self.respond(200, page("Relatório técnico", f"<a href='/admin'>Voltar aos chamados</a> · <a href='/admin/{ticket}?format=txt'>Baixar relatório</a><pre>{esc(report(t))}</pre>"))
        else:
            self.respond(404, page("Página não encontrada", ""))

    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= LIMIT:
            self.respond(413, "Requisição inválida", "text/plain; charset=utf-8")
            return
        if path not in ("/webhook", "/atendimento"):
            self.respond(404, "Não encontrado", "text/plain; charset=utf-8")
            return
        if path == "/atendimento" and not self.server.limit(self.client_address[0]):
            self.respond(429, "Aguarde antes de enviar novamente.", "text/plain; charset=utf-8")
            return
        raw = self.rfile.read(size)
        if path == "/webhook":
            cfg = self.server.cfg
            if not is_sig_valid(cfg["app_secret"], raw, self.headers.get("X-Hub-Signature-256", "")):
                self.respond(403, "Assinatura inválida", "text/plain; charset=utf-8")
                return
            try:
                events = list(parse_events(json.loads(raw), cfg["wa_account"], cfg["page_account"]))
            except (ValueError, TypeError, AttributeError):
                self.respond(400, "Formato inválido", "text/plain; charset=utf-8")
                return
            for ev in events:
                self.server.store.inbound(ev)
            self.respond(200, "OK", "text/plain; charset=utf-8")
        else:
            try:
                if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    raise ValueError("Formato de formulário inválido.")
                q = parse_qs(raw.decode("utf-8"), max_num_fields=20)
                get = lambda k: q.get(k, [""])[0]
                if get("consent") != "yes":
                    raise ValueError("Confirme o aviso de uso dos dados.")
                ticket = self.server.store.form(get("name"), get("contact"), get("description"), get("ref"))
            except (ValueError, UnicodeDecodeError) as e:
                self.respond(400, page("Confira os dados", f"<p>{esc(str(e))}</p><a href='/atendimento'>Voltar</a>"))
                return
            self.respond(200, page("Chamado recebido", f"<section><p>Protocolo: <b>{esc(ticket)}</b></p><p>A equipe vai revisar o relato e entrar em contato. Guarde o protocolo.</p></section>"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, default=DATA)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8766)
    s.add_argument("--dispatch", action="store_true", help="Processar filas se habilitadas explicitamente por ambiente")
    sub.add_parser("send-pending")
    sub.add_parser("send-owner-alerts")
    sub.add_parser("list")
    r = sub.add_parser("report")
    r.add_argument("ticket")
    r = sub.add_parser("resolve")
    r.add_argument("ticket")
    args = p.parse_args()
    if args.command == "init":
        print("Configuração local criada em:", init_config(args.data_dir))
        print("Proteja este arquivo. Não publique nem compartilhe as chaves.")
        return
    cfg = read_config(args.data_dir)
    store = Store(args.data_dir / "tickets.sqlite", cfg["key"].encode())
    if args.command == "serve":
        srv = SupportServer(("127.0.0.1", args.port), store, cfg)
        print(f"RATEC atendimento local: http://127.0.0.1:{srv.server_port}/atendimento | /admin")
        stop = threading.Event()
        if args.dispatch:
            threading.Thread(target=dispatch_loop, args=(store, cfg, stop), daemon=True).start()
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            srv.server_close()
    elif args.command == "send-pending":
        print(json.dumps(send_pending(store, cfg)))
    elif args.command == "send-owner-alerts":
        print(json.dumps(send_owner_alerts(store)))
    elif args.command == "list":
        for t in store.tickets():
            print(t["id"], t["status"], t["report"]["category"], stamp(t["updated"]))
    elif args.command == "report":
        ts = store.tickets(args.ticket)
        if not ts:
            p.error("Chamado não encontrado.")
        print(report(ts[0]))
    elif args.command == "resolve":
        store.resolve(args.ticket)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, FileNotFoundError, FileExistsError) as exc:
        print("RATEC:", str(exc), file=sys.stderr)
        sys.exit(1)
