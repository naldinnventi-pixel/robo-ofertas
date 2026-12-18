"""Planejamento e produção local em lote a partir da planilha existente, sem publicar."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import tempfile
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from pathlib import Path
from urllib.parse import urlsplit

from ratec_queue import Queue, target, utc
from ratec_schedule import next_slot


MAX_INPUT = 5 * 1024 * 1024
MAX_VALIDITY = timedelta(hours=24)
MIN_BUFFER = timedelta(minutes=10)
STORES = (
    ("Mercado Livre", ("mercadolivre.com.br", "mercadolivre.com", "mercadolibre.com", "meli.la")),
    ("Shopee", ("shopee.com.br", "shope.ee")),
    ("Amazon", ("amazon.com.br", "amzn.to", "a.co", "amzn.com", "link.amazon")),
    ("KaBuM!", ("kabum.com.br", "tidd.ly", "awin1.com")),
)


def price(value):
    text = str(value).strip().removeprefix("R$").strip()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", text):
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+(?:[.,]\d{1,2})?", text):
        text = text.replace(",", ".")
    else:
        raise ValueError("invalid_price")
    try:
        amount = Decimal(text)
        if not 0 < amount <= 1_000_000:
            raise ValueError("invalid_price")
        return amount.quantize(Decimal(".01"))
    except InvalidOperation as exc:
        raise ValueError("invalid_price") from exc


def brl(amount):
    return "R$ " + f"{amount:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def store_of(link):
    try:
        url = urlsplit(link)
        host = url.hostname or ""
        if url.scheme != "https" or url.username or url.password or url.port not in (None, 443) or not url.path:
            raise ValueError
        for name, domains in STORES:
            if any(host == domain or host.endswith("." + domain) for domain in domains):
                return name
    except ValueError:
        pass
    raise ValueError("unsupported_store")


def local_asset(base, value, extensions):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing_authorized_media")
    # Normalize both paths: Windows temporary directories may use 8.3 aliases.
    base = Path(base).resolve()
    path = (base / value).resolve()
    if not path.is_relative_to(base) or not path.is_file() or path.suffix.lower() not in extensions:
        raise ValueError("invalid_local_media")
    return path


def dt(value):
    return datetime.fromisoformat(utc(value))


@dataclass(frozen=True)
class Offer:
    key: str
    title: str
    category: str
    amount: Decimal
    discount: int
    data: dict
    caption: str
    photo: Path
    voice: Path | None
    expires_at: str
    style: str
    verification: dict | None = None

    def summary(self):
        return {"id": self.key[:12], "title": self.title, "category": self.category, "price": brl(self.amount),
                "hook": self.data["hook"], "style": self.style, "expires_at": self.expires_at}


def make_offer(row, review, base, now):
    link = (row.get("link_afiliado") or "").strip()
    store = store_of(link)
    title = " ".join((row.get("titulo") or "").split())
    category = " ".join((row.get("categoria") or "geral").split())[:50]
    if not title or len(title) > 240:
        raise ValueError("invalid_title")
    current = price(row.get("preco_por"))
    if review.get("rights_confirmed") is not True:
        raise ValueError("missing_authorized_media")
    # Uma mudança de preço invalida a conferência, ainda que o SKU seja o mesmo.
    if price(review.get("verified_price")) != current:
        raise ValueError("price_changed")
    try:
        if not isinstance(review["checked_at"],str) or not isinstance(review["valid_until"],str):
            raise ValueError
        checked, expiry = dt(review["checked_at"]), dt(review["valid_until"])
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise ValueError("invalid_validity") from exc
    if checked > now or expiry <= now + MIN_BUFFER or expiry <= checked or expiry - checked > MAX_VALIDITY:
        raise ValueError("expired_or_unverified")
    photo = local_asset(base, review.get("photo"), {".png", ".jpg", ".jpeg", ".webp"})
    voice = local_asset(base, review["voice"], {".wav", ".mp3", ".m4a"}) if review.get("voice") else None
    # Preço de referência também precisa estar confirmado; não confiar só na coluna preco_de.
    old, discount = None, 0
    if review.get("verified_old_price") is not None and row.get("preco_de"):
        try:
            candidate = price(row["preco_de"])
            if candidate == price(review["verified_old_price"]) and candidate > current:
                old = candidate
                discount = int(((candidate - current) * 100 / candidate).to_integral_value(rounding=ROUND_FLOOR))
        except ValueError:
            pass
    verification = review.get("verification")
    if verification is not None:
        expected = {"store":store,"item_id":(row.get("ml_id") or "").strip(),"title":title,
                    "link":link,"price":str(current),"old_price":str(old) if old and discount else None}
        if not isinstance(verification,dict) or verification!=expected:
            # Um desconto inferior a 1% não é mostrado nem precisa conferir referência.
            if not (isinstance(verification,dict) and verification=={**expected,"old_price":str(old)} and old and not discount):
                raise ValueError("verification_mismatch")
        verification=expected
    # Mesma oferta e preço não voltam à fila apenas por renderizar outro MP4.
    identity = (row.get("ml_id") or "").strip()
    product = store + ":" + identity if identity else link
    key = hashlib.sha256(f"{product}\n{current}".encode()).hexdigest()
    choices = ("product", "price", "saving") if discount else ("product", "price")
    hook = choices[int(key[:8], 16) % len(choices)]
    style = {"product":"standard", "price":"impact", "saving":"calm"}[hook]
    data = {"title": title, "price": str(current), "store": store, "hook": hook,
            "cta": "Confira as condições no grupo RATEC."}
    if old and discount:
        data.update(old_price=str(old), discount=discount)
    caption = f"{title}\n{brl(current)} na {store}."
    if old and discount:
        caption += f" De {brl(old)} ({discount}% sobre o preço de referência)."
    caption += "\nConfira preço, frete e disponibilidade no momento da compra.\nLink de afiliado: " + link
    if len(caption) > 1024:  # limite mais restrito entre os destinos suportados
        raise ValueError("caption_too_long")
    return Offer(key,title[:100].rstrip(),category,current,discount,data,caption,photo,voice,utc(expiry),style,verification)


def load_offers(csv_path, approvals_path, now=None):
    csv_path, approvals_path = Path(csv_path), Path(approvals_path)
    if any(p.stat().st_size > MAX_INPUT for p in (csv_path, approvals_path)):
        raise ValueError("Arquivos de entrada excedem 5 MiB.")
    reviews = json.loads(approvals_path.read_text(encoding="utf-8-sig"))
    if not isinstance(reviews, list):
        raise ValueError("O manifesto precisa ser uma lista.")
    by_link = {}
    for item in reviews:
        if not isinstance(item,dict) or not isinstance(item.get("link_afiliado"),str):
            raise ValueError("Cada conferência precisa do link_afiliado.")
        link = item["link_afiliado"].strip()
        if link in by_link:
            raise ValueError("Manifesto contém link duplicado.")
        by_link[link] = item
    base = approvals_path.resolve().parent
    current = dt(now) if now is not None else dt(utc())
    items, seen, skipped = [], set(), Counter()
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not {"titulo","preco_por","link_afiliado"}.issubset(reader.fieldnames or []):
            raise ValueError("Planilha incompatível: use titulo, preco_por e link_afiliado.")
        for row in reader:
            review = by_link.get((row.get("link_afiliado") or "").strip())
            if not review:
                skipped["not_reviewed"] += 1
                continue
            try:
                item = make_offer(row,review,base,current)
            except ValueError as exc:
                skipped[str(exc)] += 1
                continue
            if item.key in seen:
                skipped["duplicate_offer"] += 1
                continue
            seen.add(item.key)
            items.append(item)
    # Intercalar categorias, priorizando descontos efetivamente confirmados.
    items.sort(key=lambda item: (-item.discount, item.expires_at, item.key))
    groups = defaultdict(deque)
    for item in items:
        groups[item.category.casefold()].append(item)
    ordered = []
    while groups:
        for category in list(groups):
            ordered.append(groups[category].popleft())
            if not groups[category]:
                del groups[category]
    return ordered, dict(skipped)


def render_item(item, output, *, narrate=False, piper=None, model=None):
    if narrate or item.voice:
        from ratec_local import produzir
        return produzir(item.data,output,photo=item.photo,voice=item.voice,
                        piper=piper,model=model,style=item.style)
    from ratec_editor import render_offer
    return render_offer(item.data,output,photo_path=item.photo,style=item.style)


def prepare(queue, items, destinations, *, limit=3, records=(), privacy="private", made_for_kids=None,
            narrate=False, piper=None, model=None, now=None, renderer=render_item):
    destinations = sorted(set(f"{p}:{a}" for p,a in map(target,destinations)))
    if not destinations or not 1 <= limit <= 10:
        raise ValueError("Escolha os destinos e limite de 1 a 10 ofertas.")
    if privacy not in ("public","private") or (any(d.startswith("youtube:") for d in destinations) and
            type(made_for_kids) is not bool):
        raise ValueError("Informe a visibilidade e classificação de público do YouTube.")
    if bool(piper) != bool(model):
        raise ValueError("Informe os dois arquivos Piper juntos.")
    results, rendered = [], 0
    for item in items:
        if rendered >= limit:
            break
        def slots():
            current = dt(now) if now is not None else dt(utc())
            result = {}
            for dest in destinations:
                if queue.existing_offer(item.key,dest):
                    continue
                due, basis = next_slot(queue,dest,records,now=current)
                if dt(due) + MIN_BUFFER < dt(item.expires_at):
                    result[dest] = (due,basis)
            return result
        available = slots()
        if not available:
            results.append({**item.summary(),"status":"duplicate_or_no_slot"})
            continue
        rendered += 1
        jobs = []
        try:
            with tempfile.TemporaryDirectory(prefix="offer-",dir=queue.root) as tmp:
                video = renderer(item,Path(tmp)/"offer.mp4",narrate=narrate,piper=piper,model=model)
                # Reavaliar o horário e as duplicatas depois do processamento de vídeo.
                for dest,(due,basis) in slots().items():
                    enqueued = queue.enqueue(video,item.title,item.caption,[dest],due,rights_confirmed=True,
                                             privacy=privacy,made_for_kids=made_for_kids,source_key=item.key,
                                             expires_at=item.expires_at,verification=item.verification)
                    jobs.extend({**job,"due":due,"schedule_basis":basis} for job in enqueued)
            results.append({**item.summary(),"status":"queued" if jobs else "duplicate_or_no_slot","jobs":jobs})
        except Exception as exc:
            # Não imprimir URLs, caminhos de origem ou chaves em mensagens de exceção.
            results.append({**item.summary(),"status":"partial_error" if jobs else "render_or_queue_failed","jobs":jobs,"error_type":type(exc).__name__})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv",required=True,type=Path)
    parser.add_argument("--reviews",required=True,type=Path)
    parser.add_argument("--root",default="ratec-data",type=Path)
    parser.add_argument("--limit",type=int,default=3)
    parser.add_argument("--prepare",action="store_true",help="Renderizar e enfileirar; não envia")
    parser.add_argument("--target",action="append",default=[])
    parser.add_argument("--privacy",choices=("private","public"),default="private")
    parser.add_argument("--made-for-kids",choices=("yes","no"))
    parser.add_argument("--metrics",type=Path)
    parser.add_argument("--narrate",action="store_true")
    parser.add_argument("--piper-exe",type=Path)
    parser.add_argument("--piper-modelo",type=Path)
    args = parser.parse_args()
    try:
        if not 1 <= args.limit <= 10:
            raise ValueError("Limite de 1 a 10.")
        items, skipped = load_offers(args.csv,args.reviews)
        result = {"eligible":len(items),"skipped":skipped,"plan":[item.summary() for item in items[:args.limit]]}
        if args.prepare:
            metrics = json.loads(args.metrics.read_text(encoding="utf-8")) if args.metrics else []
            if not isinstance(metrics,list):
                raise ValueError("Métricas precisam ser uma lista.")
            result["preparation"] = prepare(Queue(args.root),items,args.target,limit=args.limit,
                    records=metrics,privacy=args.privacy,
                    made_for_kids=None if args.made_for_kids is None else args.made_for_kids=="yes",
                    narrate=args.narrate or bool(args.piper_exe),piper=args.piper_exe,model=args.piper_modelo)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (OSError, ValueError) as exc:
        parser.exit(2,f"Erro: {type(exc).__name__}: consulte formato e arquivos de entrada.\n")


if __name__ == "__main__":
    raise SystemExit(main())
