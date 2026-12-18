"""Painel local e CLI da fila de publicação do RATEC."""
from __future__ import annotations

import argparse
import html
import json
import time
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from ratec_publish import run_due
from ratec_queue import Queue, STATES, target
from ratec_schedule import BRT, next_slot

LABELS = {"queued": "Agendado", "processing": "Em envio", "submitted": "Recebido pela plataforma",
          "published": "Publicado", "blocked": "Bloqueado", "needs_review": "Revisar envio", "cancelled": "Cancelado"}
REASONS = {"price_changed":"Preço mudou na loja", "reference_price_changed":"Preço de referência mudou",
           "missing_ml_token":"Token de conferência Mercado Livre ausente",
           "missing_shopee_credentials":"Credenciais de conferência Shopee ausentes",
           "stock_not_confirmed":"Estoque não confirmado", "inactive_or_not_new":"Produto indisponível ou alterado",
           "verification_unavailable":"Reconsulta à loja não disponível",
           "product_identity_mismatch":"Identidade do anúncio alterada", "title_changed":"Título do anúncio mudou",
           "ambiguous_variations":"Produto com variações sem seleção", "ambiguous_price_range":"Faixa de preço ambígua",
           "product_link_mismatch":"Link não corresponde ao produto", "shopee_product_not_found":"Produto não encontrado",
           "shopee_api_error":"Shopee não confirmou a oferta", "currency_mismatch":"Moeda incompatível",
           "verification_mismatch":"Dados de conferência incompatíveis","offer_expired": "Oferta vencida: preço precisa de nova conferência", "target_not_enabled": "Destino não habilitado", "missing_token": "Credencial ausente",
           "public_delivery_not_authorized": "Visibilidade incompatível", "missing_chat_id": "Chat não configurado",
           "invalid_bot_token": "Token do bot inválido", "telegram_caption_too_long": "Legenda excede limite",
           "missing_meta_id_or_version": "Conta ou versão Meta ausente", "invalid_media": "Mídia inválida",
           "remote_result_uncertain": "Confirme na plataforma antes de reenviar",
           "interrupted": "Envio interrompido; confira a plataforma",
           "telegram_silent": "Entregue sem som", "tiktok_inbox_draft": "Rascunho na caixa de entrada",
           "youtube_upload_received": "Upload recebido; processamento remoto",
           "instagram_media_published": "Publicação confirmada", "facebook_processing": "Processamento remoto"}


def render(queue, state="", platform="", search=""):
    e = lambda x: html.escape(str(x), quote=True)
    counts = queue.counts()
    cards = "".join(f'<a class="card" href="?state={s}"><strong>{counts.get(s, 0)}</strong><span>{LABELS[s]}</span></a>' for s in STATES)
    options = '<option value="">Todos os estados</option>' + "".join(
        f'<option value="{s}"{" selected" if s==state else ""}>{LABELS[s]}</option>' for s in STATES)
    nets = '<option value="">Todas as redes</option>' + "".join(
        f'<option{" selected" if p==platform else ""}>{p}</option>' for p in ("telegram","tiktok","instagram","facebook","youtube"))
    # SQL com parâmetros; não apresenta tokens, mídia, legenda privada nem caminhos.
    clauses, params = [], []
    if state in STATES:
        clauses.append("state=?")
        params.append(state)
    if platform in ("telegram","tiktok","instagram","facebook","youtube"):
        clauses.append("platform=?")
        params.append(platform)
    if search:
        clauses.append("instr(lower(title || ' ' || account), lower(?))>0")
        params.append(search[:100])
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with queue.connect() as db:
        total = db.execute("SELECT COUNT(*) FROM jobs" + where, params).fetchone()[0]
        jobs = list(db.execute("SELECT title,account,platform,due,state,detail,remote_id,(SELECT expires_at FROM offer_jobs WHERE job_id=jobs.id) AS expiry FROM jobs" + where +
                               " ORDER BY due DESC,id LIMIT 200", params))
    def expiry_label(job):
        if not job["expiry"]:
            return ""
        local = datetime.fromisoformat(job["expiry"]).astimezone(BRT).strftime("%d/%m/%Y %H:%M")
        return f"<small>Válida até {e(local)}</small>"
    rows = "".join('<tr>' +
        f'<td><b>{e(j["title"])}</b><small>{e(j["account"])}</small></td><td>{e(j["platform"])}</td>' +
        f'<td>{e(datetime.fromisoformat(j["due"]).astimezone(BRT).strftime("%d/%m/%Y %H:%M"))}{expiry_label(j)}</td>' +
        f'<td><span class="pill {e(j["state"])}">{e(LABELS.get(j["state"], j["state"]))}</span></td>' +
        f'<td>{e(REASONS.get(j["detail"], "—"))}<small>{e(j["remote_id"] or "")}</small></td></tr>' for j in jobs)
    if not rows:
        rows = '<tr><td colspan="5" class="empty">Nenhuma publicação nesta seleção.</td></tr>'
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RATEC AI HUB | Publicações</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#0b1017;color:#eef1f5;font:15px system-ui,sans-serif}}header{{border-bottom:1px solid #25313e;padding:20px max(24px,calc((100vw - 1280px)/2));display:flex;justify-content:space-between;align-items:center}}header b{{font-size:21px;letter-spacing:-.8px}}header b span{{color:#67e7bb}}header small,small{{color:#9daec1;display:block}}main{{max-width:1280px;margin:auto;padding:32px 24px}}h1{{font-size:32px;letter-spacing:-1.2px;margin:0 0 6px}}p{{color:#9daec1;margin:0 0 24px}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin-bottom:28px}}.card{{color:inherit;text-decoration:none;background:#151d28;border:1px solid #25313e;border-radius:12px;padding:18px}}.card:hover{{border-color:#67e7bb}}.card strong{{font-size:30px;display:block;margin-bottom:4px}}.card span{{font-size:13px;color:#b5c2d1}}section{{background:#151d28;border:1px solid #25313e;border-radius:14px;overflow:hidden}}form{{display:flex;gap:10px;padding:18px;flex-wrap:wrap;border-bottom:1px solid #25313e}}input,select,button{{background:#0d141e;border:1px solid #354454;border-radius:8px;padding:11px;color:#edf2f8;font:inherit}}input{{flex:1;min-width:160px}}button{{background:#67e7bb;color:#11221d;border:0;font-weight:bold;cursor:pointer}}.table{{overflow:auto}}table{{width:100%;border-collapse:collapse;text-align:left;min-width:730px}}th,td{{padding:15px 18px;border-bottom:1px solid #25313e}}th{{color:#9daec1;font-size:12px;font-weight:600;text-transform:uppercase}}td small{{font-size:12px;margin-top:4px}}.pill{{white-space:nowrap;background:#263548;color:#c2d7ed;padding:6px 9px;border-radius:6px;font-size:12px}}.published{{background:#173a31;color:#77e7b9}}.blocked,.needs_review{{background:#432c24;color:#ffc094}}.empty{{text-align:center;padding:40px;color:#9daec1}}footer{{padding:16px 18px;color:#a7b6c7;font-size:13px}}a{{color:#67e7bb}}
</style></head><body><header><b>RATEC<span> AI HUB</span></b><small>Local • somente leitura</small></header><main>
<h1>Publicações</h1><p>Fila de vídeos e resultado dos envios. Horários de Brasília (UTC−3).</p><div class="cards">{cards}</div>
<section><form><input name="q" value="{e(search)}" placeholder="Buscar título ou conta" aria-label="Buscar"><select name="platform" aria-label="Rede">{nets}</select><select name="state" aria-label="Estado">{options}</select><button>Filtrar</button><a href="/">Limpar</a></form>
<div class="table"><table><thead><tr><th>Vídeo / conta</th><th>Rede</th><th>Agendamento</th><th>Estado</th><th>Resultado / ID remoto</th></tr></thead><tbody>{rows}</tbody></table></div><footer>Exibindo {len(jobs)} de {total} registros. Atualize a página para ver alterações.</footer></section>
</main></body></html>"""


def serve(queue, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                self.send_error(403)
                return
            url = urlsplit(self.path)
            if url.path != "/":
                self.send_error(404)
                return
            query = parse_qs(url.query)
            body = render(queue, query.get("state", [""])[0], query.get("platform", [""])[0], query.get("q", [""])[0]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Painel: http://127.0.0.1:{port}")
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="ratec-data", help="Dados locais, fora do Git")
    commands = parser.add_subparsers(dest="command", required=True)
    enqueue = commands.add_parser("enqueue")
    enqueue.add_argument("--video", required=True)
    produce = commands.add_parser("produce", help="Renderizar localmente e adicionar à fila (não envia)")
    produce.add_argument("--input", required=True, type=Path)
    produce.add_argument("--foto", type=Path)
    produce.add_argument("--clipe", type=Path)
    produce.add_argument("--voz", type=Path)
    produce.add_argument("--trilha", type=Path)
    produce.add_argument("--piper-exe", type=Path)
    produce.add_argument("--piper-modelo", type=Path)
    produce.add_argument("--style", choices=("standard","impact","calm"), default="calm")
    for cmd in (enqueue, produce):
        cmd.add_argument("--title", required=True)
        cmd.add_argument("--caption", default="")
        cmd.add_argument("--target", action="append", required=True)
        when = cmd.add_mutually_exclusive_group(required=True)
        when.add_argument("--at")
        when.add_argument("--auto", action="store_true")
        cmd.add_argument("--metrics", help="JSON local com destination/published_at/views, opcional")
        cmd.add_argument("--rights-confirmed", action="store_true", required=True)
        cmd.add_argument("--privacy", choices=("private","public"), default="private")
        cmd.add_argument("--made-for-kids", choices=("yes","no"))
    commands.add_parser("list")
    worker = commands.add_parser("run")
    worker.add_argument("--live", action="store_true")
    worker.add_argument("--limit", type=int, default=20)
    worker.add_argument("--watch", action="store_true", help="Executar a cada minuto, até Ctrl+C")
    for command in ("cancel","retry-blocked"):
        commands.add_parser(command).add_argument("id")
    commands.add_parser("recover")
    commands.add_parser("backup").add_argument("destination")
    commands.add_parser("dashboard").add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    queue = Queue(args.root)
    try:
        if args.command in ("enqueue", "produce"):
            extra = dict(rights_confirmed=args.rights_confirmed, privacy=args.privacy,
                         made_for_kids=None if args.made_for_kids is None else args.made_for_kids=="yes")
            destinations = list(dict.fromkeys(f"{p}:{a}" for p,a in map(target,args.target)))
            if any(d.startswith("youtube:") for d in destinations) and args.made_for_kids is None:
                raise ValueError("Classifique o público do vídeo do YouTube (infantil: sim/não).")
            records = []
            if args.metrics:
                with open(args.metrics, encoding="utf-8") as f:
                    records = json.load(f)
                if not isinstance(records,list):
                    raise ValueError("Métricas devem ser uma lista JSON.")
            def schedule(video):
                if args.at:
                    return queue.enqueue(video,args.title,args.caption,destinations,args.at,**extra)
                result = []
                for dest in destinations:
                    due, source = next_slot(queue,dest,records)
                    result.extend({**r,"schedule_basis":source,"suggested_due":due} for r in
                                  queue.enqueue(video,args.title,args.caption,[dest],due,**extra))
                return result
            if args.command == "enqueue":
                result = schedule(args.video)
            else:
                from ratec_local import produzir
                data = json.loads(args.input.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("Oferta deve ser um objeto JSON.")
                if not args.foto and not args.clipe:
                    raise ValueError("Forneça imagem ou filmagem local autorizada.")
                # A produção combinada não busca imagens de URLs da oferta.
                for key in ("image", "imagem", "image_url", "imagem_url", "photo_url"):
                    data.pop(key, None)
                with tempfile.TemporaryDirectory(dir=queue.root, prefix="render-") as tmp:
                    video = produzir(data,Path(tmp) / "video.mp4",photo=args.foto,footage=args.clipe,
                                     voice=args.voz,music=args.trilha,piper=args.piper_exe,model=args.piper_modelo,
                                     style=args.style)
                    result = schedule(video)
        elif args.command == "run":
            if args.watch:
                try:
                    while True:
                        if args.live:
                            queue.recover()
                        results = run_due(queue, live=args.live, limit=args.limit)
                        if results:
                            print(json.dumps(results, ensure_ascii=True), flush=True)
                        time.sleep(60)
                except KeyboardInterrupt:
                    return 0
            result = run_due(queue, live=args.live, limit=args.limit)
        elif args.command == "list":
            result = queue.list()
        elif args.command == "cancel":
            queue.cancel(args.id); result = "cancelled"
        elif args.command == "retry-blocked":
            queue.retry_blocked(args.id); result = "queued"
        elif args.command == "recover":
            result = {"needs_review":queue.recover()}
        elif args.command == "backup":
            result = str(queue.backup(args.destination))
        else:
            serve(queue,args.port)
            return 0
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (OSError,ValueError,RuntimeError) as exc:
        parser.exit(2, f"Erro: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
