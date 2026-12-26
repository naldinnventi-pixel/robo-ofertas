"""WhatsApp-only runtime for RATEC. No Facebook/Messenger dispatch, private dashboard.

The HTTPS reverse proxy must target only the webhook listener, never the dashboard.
No sockets are exposed outside loopback by this program.
"""
import argparse
import json
import os
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from ratec_support import (
    DATA, CONFIG, ID_RE, Handler, Store, SupportServer, read_config, send_pending,
)

SITE_ORIGIN = "https://rattech.netlify.app"


class WebhookOnlyHandler(Handler):
    def allowed_path(self):
        if urlsplit(self.path).path != "/webhook":
            self.respond(404, "Não encontrado", "text/plain; charset=utf-8")
            return False
        return True

    def do_GET(self):
        if self.allowed_path():
            super().do_GET()

    def do_POST(self):
        if self.allowed_path():
            super().do_POST()


class PrivateHandler(Handler):
    def allowed_path(self):
        if urlsplit(self.path).path == "/webhook":
            self.respond(404, "Não encontrado", "text/plain; charset=utf-8")
            return False
        return True

    def do_GET(self):
        if self.allowed_path():
            super().do_GET()

    def do_POST(self):
        if self.allowed_path():
            super().do_POST()


def configured(cfg, env):
    """Return only readiness booleans; never expose secrets, IDs or PII."""
    return {
        "whatsapp_phone_id": bool(ID_RE.fullmatch(cfg.get("wa_account", ""))),
        "meta_app_secret": len(cfg.get("app_secret", "")) >= 16,
        "webhook_verify_token": len(cfg.get("verify_token", "")) >= 20,
        "whatsapp_access_token": bool(env.get("RATEC_SUPPORT_WA_TOKEN", "").strip()),
        "graph_api_version": bool(re.fullmatch(r"v[0-9]+\.[0-9]+", env.get("RATEC_SUPPORT_GRAPH_VERSION", ""))),
        "real_send_flag": env.get("RATEC_SUPPORT_SEND_ENABLED") == "1",
    }


def whatsapp_config(cfg):
    return dict(cfg, page_account="")


def sending_env(env):
    """Opt-in dispatch to the published site, never private form references."""
    result = dict(env)
    result.update(RATEC_SUPPORT_SITE_URL=SITE_ORIGIN, RATEC_SUPPORT_INTAKE_MODE="whatsapp_handoff")
    result.pop("RATEC_SUPPORT_PAGE_TOKEN", None)
    result.pop("RATEC_SUPPORT_OWNER_BOT_TOKEN", None)
    result.pop("RATEC_SUPPORT_OWNER_ALERTS_ENABLED", None)
    return result


def make_servers(store, cfg, admin_port=8766, webhook_port=8767):
    cfg = whatsapp_config(cfg)
    admin = SupportServer(("127.0.0.1", admin_port), store, cfg)
    admin.RequestHandlerClass = PrivateHandler
    try:
        webhook = SupportServer(("127.0.0.1", webhook_port), store, cfg)
        webhook.RequestHandlerClass = WebhookOnlyHandler
    except Exception:
        admin.server_close()
        raise
    return admin, webhook


def wa_dispatch(store, cfg, stop, env):
    while not stop.is_set():
        try:
            send_pending(store, whatsapp_config(cfg), sending_env(env))
        except (ValueError, OSError):
            # No request data, tokens, or customer information in logs.
            print("RATEC WhatsApp: despacho bloqueado; confira a configuração.", flush=True)
        stop.wait(30)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    serve = sub.add_parser("serve")
    serve.add_argument("--admin-port", type=int, default=8766)
    serve.add_argument("--webhook-port", type=int, default=8767)
    serve.add_argument("--dispatch", action="store_true")
    args = parser.parse_args()
    try:
        cfg = read_config(args.data_dir)
    except (ValueError, FileNotFoundError, OSError, KeyError):
        parser.error("Configuração local ausente ou inválida; execute ratec_support.py init.")
    checks = configured(cfg, os.environ)
    if args.command == "status":
        print(json.dumps({
            "config": checks,
            "local_callback_path": "/webhook",
            "published_intake": SITE_ORIGIN + "/atendimento/",
            "production_connectivity_verified": False,
            "note": "Checagem offline. Não verifica token na Meta nem disponibilidade HTTPS.",
        }, ensure_ascii=False, indent=2))
        return
    if not all(checks[k] for k in ("whatsapp_phone_id", "meta_app_secret", "webhook_verify_token")):
        parser.error("Configure o ID do telefone, o segredo do app e o token de verificação primeiro.")
    if args.dispatch and not all(checks[k] for k in ("whatsapp_access_token", "graph_api_version", "real_send_flag")):
        parser.error("Envio real exige token, versão Graph e autorização explícita.")
    if args.admin_port == args.webhook_port or not all(1 <= x <= 65535 for x in (args.admin_port,args.webhook_port)):
        parser.error("Informe duas portas locais válidas e distintas.")
    store = Store(args.data_dir / "tickets.sqlite", cfg["key"].encode())
    admin, webhook = make_servers(store, cfg, args.admin_port, args.webhook_port)
    stop = threading.Event()
    worker = threading.Thread(target=admin.serve_forever, daemon=True)
    worker.start()
    print(f"Painel privado: http://127.0.0.1:{admin.server_port}/admin", flush=True)
    print(f"Destino local exclusivo do proxy HTTPS: http://127.0.0.1:{webhook.server_port}/webhook", flush=True)
    print("Envio real " + ("habilitado" if args.dispatch else "desativado"), flush=True)
    if args.dispatch:
        threading.Thread(target=wa_dispatch, args=(store,cfg,stop,dict(os.environ)),daemon=True).start()
    try:
        webhook.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        admin.shutdown()
        admin.server_close()
        webhook.server_close()
        worker.join(5)


if __name__ == "__main__":
    main()
