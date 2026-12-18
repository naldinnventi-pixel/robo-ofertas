"""Conferir ofertas nas APIs autorizadas e alimentar o produtor local, sem publicar."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
import time
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from ratec_batch import MAX_INPUT, local_asset, price, store_of, load_offers, prepare
from ratec_publish import NoRedirect
from ratec_queue import Queue, target, utc

ML = "https://api.mercadolibre.com"
SHOPEE = "https://open-api.affiliate.shopee.com.br/graphql"
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VOICE_EXTENSIONS = {".wav", ".mp3", ".m4a"}
MEDIA_LIMIT = 12 * 1024 * 1024
JSON_LIMIT = 2 * 1024 * 1024
CDN = {"Mercado Livre": ("mlstatic.com",), "Shopee": ("susercontent.com", "shopeemobile.com", "shopee.com.br")}


class VerificationError(ValueError):
    """Código estável para relatórios (sem valores de token, URL ou corpo remoto)."""


def fail(code):
    raise VerificationError(code)


def normalized(text):
    return " ".join(str(text or "").split()).casefold()


def matches_title(csv_title, remote_title):
    expected, actual = normalized(csv_title), normalized(remote_title)
    # Os coletores originais limitam o título a 120 caracteres.
    if not expected or not actual:
        return False
    return actual == expected or expected == normalized(str(remote_title)[:120])


def host_allowed(url, domains):
    try:
        u = urlsplit(url)
        host = u.hostname or ""
        return (u.scheme == "https" and u.username is None and u.password is None and
                u.port in (None,443) and not u.fragment and
                any(host == d or host.endswith("." + d) for d in domains))
    except (TypeError, ValueError, AttributeError):
        return False


class Reader:
    """Transporte restrito aos endpoints declarados; sem seguir redirecionamentos."""
    def __init__(self, env=None, opener=None, clock=time.time):
        self.env = os.environ if env is None else env
        self.opener = opener or build_opener(NoRedirect())
        self.clock = clock

    def read(self, url, *, data=None, headers=None, limit=JSON_LIMIT):
        request = Request(url,data=data,headers=headers or {},method="POST" if data is not None else "GET")
        with self.opener.open(request,timeout=25) as response:
            raw = response.read(limit+1)
        if not raw or len(raw)>limit:
            fail("invalid_remote_size")
        return raw

    def json(self, url, *, data=None, headers=None):
        result = json.loads(self.read(url,data=data,headers=headers))
        if not isinstance(result,dict):
            fail("invalid_remote_response")
        return result

    def mercado_livre(self, item_id):
        if not re.fullmatch(r"MLB\d{1,20}", item_id):
            fail("invalid_product_id")
        token = self.env.get("RATEC_ML_ACCESS_TOKEN","").strip()
        if not token:
            fail("missing_ml_token")
        headers = {"Authorization":"Bearer "+token,"Accept":"application/json"}
        item = self.json(f"{ML}/items/{item_id}",headers=headers)
        sale = self.json(f"{ML}/items/{item_id}/sale_price?context=channel_marketplace",headers=headers)
        return item, sale

    def shopee(self, item_id, title):
        if not re.fullmatch(r"shp_\d{1,20}", item_id):
            fail("invalid_product_id")
        app = self.env.get("SHOPEE_APP_ID","").strip()
        secret = self.env.get("SHOPEE_SECRET","").strip()
        if not app or not secret:
            fail("missing_shopee_credentials")
        # Manter a consulta já utilizada pelo coletor existente; comparar itemId
        # e link da resposta. Não presumir que itemId seja um filtro disponível.
        keyword = json.dumps(" ".join(title.split())[:120],ensure_ascii=True)
        query = ("query{productOfferV2(keyword:"+keyword+",sortType:2,page:1,limit:30)"
                 "{nodes{itemId productName priceMin priceMax imageUrl offerLink productLink}}}")
        data = json.dumps({"query":query},separators=(",",":")).encode()
        stamp = str(int(self.clock()))
        signature = hashlib.sha256(app.encode()+stamp.encode()+data+secret.encode()).hexdigest()
        result = self.json(SHOPEE,data=data,headers={"Content-Type":"application/json",
                           "Authorization":f"SHA256 Credential={app}, Timestamp={stamp}, Signature={signature}"})
        if result.get("errors"):
            fail("shopee_api_error")
        nodes = (result.get("data") or {}).get("productOfferV2",{}).get("nodes")
        if not isinstance(nodes,list):
            fail("invalid_remote_response")
        matching = [n for n in nodes if isinstance(n,dict) and str(n.get("itemId")) == item_id[4:]]
        if len(matching)!=1:
            fail("shopee_product_not_found")
        return matching[0]

    def image(self, url, store):
        if not host_allowed(url,CDN.get(store,())):
            fail("unapproved_media_host")
        return self.read(url,headers={"Accept":"image/jpeg,image/png,image/webp"},limit=MEDIA_LIMIT)


def api_price(value):
    # API usa decimal com ponto, ao contrário da planilha localizada em pt-BR.
    # Jamais converter uma fração de milésimos em milhares nem arredondar centavos.
    raw = str(value).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",raw) or len(raw)>40:
        fail("invalid_remote_price")
    try:
        amount=Decimal(raw)
        cents=amount.quantize(Decimal(".01"))
        if amount!=cents or not 0<cents<=1_000_000:
            fail("invalid_remote_price")
        return cents
    except InvalidOperation:
        fail("invalid_remote_price")


def approved_product(row):
    link = (row.get("link_afiliado") or "").strip()
    store = store_of(link)
    item_id = (row.get("ml_id") or "").strip()
    if store=="Mercado Livre" and not re.fullmatch(r"MLB\d{1,20}",item_id):
        fail("invalid_product_id")
    if store=="Shopee" and not re.fullmatch(r"shp_\d{1,20}",item_id):
        fail("invalid_product_id")
    if store not in CDN:
        fail("unsupported_provider")
    title = " ".join((row.get("titulo") or "").split())
    if not title or len(title)>240:
        fail("invalid_title")
    return store,item_id,title,link


def observe(row, reader):
    """Consulta um produto específico, compara preço e identidade com a planilha."""
    store,item_id,title,link = approved_product(row)
    expected = price(row.get("preco_por"))
    if (row.get("cupom") or "").strip():
        fail("coupon_requires_manual_review")
    old = None
    images = []
    if store=="Mercado Livre":
        item,sale = reader.mercado_livre(item_id)
        if item.get("id")!=item_id or item.get("site_id")!="MLB":
            fail("product_identity_mismatch")
        if not matches_title(title,item.get("title")):
            fail("title_changed")
        if item.get("status")!="active" or item.get("condition")!="new":
            fail("inactive_or_not_new")
        qty = item.get("available_quantity")
        if type(qty) is not int or qty<1:
            fail("stock_not_confirmed")
        if item.get("currency_id")!="BRL" or sale.get("currency_id")!="BRL":
            fail("currency_mismatch")
        actual = api_price(sale.get("amount"))
        # Se houver várias opções de produto, não atribuir o preço mínimo a qualquer delas.
        # Sem seleção explícita de variação, não confirmar um anúncio com variantes.
        if item.get("variations"):
            fail("ambiguous_variations")
        # Links diretos que têm um ID de anúncio diferente não podem ser confirmados.
        # Links curtos são atestados no cadastro de mídia, sem seguirmos redirects.
        match = re.search(r"MLB-?(\d+)",urlsplit(link).path,re.I)
        if match and "MLB"+match.group(1)!=item_id:
            fail("product_link_mismatch")
        if sale.get("regular_amount") is not None:
            try:
                old = api_price(sale["regular_amount"])
            except VerificationError:
                old = None
        images = [p.get("secure_url") for p in item.get("pictures",[]) if isinstance(p,dict)]
        images += [item.get("secure_thumbnail")]
    else:
        node = reader.shopee(item_id,title)
        if str(node.get("itemId"))!=item_id[4:]:
            fail("product_identity_mismatch")
        if not matches_title(title,node.get("productName")):
            fail("title_changed")
        if link not in (node.get("offerLink"),node.get("productLink")):
            fail("product_link_mismatch")
        actual = api_price(node.get("priceMin"))
        if api_price(node.get("priceMax")) != actual:
            fail("ambiguous_price_range")
        # O coletor antigo estima o preço anterior a partir de priceDiscountRate.
        # Não usar essa estimativa como se fosse preço de referência confirmado.
        images = [node.get("imageUrl")]
    if actual != expected:
        fail("price_changed")
    if old is not None:
        try:
            if old<=actual or old!=price(row.get("preco_de")):
                old=None
        except ValueError:
            old=None
    return {"store":store,"item_id":item_id,"title":title,"link":link,"price":str(actual),
            "old_price":None if old is None else str(old),"images":[u for u in images if isinstance(u,str)]}


def read_inputs(csv_path, registry_path):
    csv_path,registry_path=Path(csv_path),Path(registry_path)
    if any(p.stat().st_size>MAX_INPUT for p in (csv_path,registry_path)):
        raise ValueError("inputs_too_large")
    registry=json.loads(registry_path.read_text(encoding="utf-8-sig"))
    if not isinstance(registry,list):
        raise ValueError("invalid_registry")
    entries={}
    for r in registry:
        if not isinstance(r,dict) or not isinstance(r.get("product_id"),str) or not isinstance(r.get("link_afiliado"),str):
            raise ValueError("invalid_registry_entry")
        k=(r["product_id"].strip(),r["link_afiliado"].strip())
        if k in entries:
            raise ValueError("duplicate_registry_entry")
        entries[k]=r
    with csv_path.open(encoding="utf-8-sig",newline="") as f:
        rows=csv.DictReader(f)
        if not {"ml_id","titulo","preco_por","link_afiliado"}.issubset(rows.fieldnames or []):
            raise ValueError("invalid_csv")
        return list(rows),entries


def candidates(rows, registry, base):
    items,skipped,seen=[],Counter(),set()
    for row in reversed(rows):
        key=((row.get("ml_id") or "").strip(),(row.get("link_afiliado") or "").strip())
        if key in seen:
            skipped["duplicate_csv"]+=1
            continue
        seen.add(key)
        entry=registry.get(key)
        if not entry or entry.get("rights_confirmed") is not True:
            skipped["media_not_authorized"]+=1
            continue
        try:
            store,*_=approved_product(row)
            price(row.get("preco_por"))
            if (row.get("cupom") or "").strip():
                fail("coupon_requires_manual_review")
            if bool(entry.get("photo"))==bool(entry.get("image_url")):
                fail("choose_one_photo_source")
            if entry.get("photo"):
                local_asset(base,entry["photo"],PHOTO_EXTENSIONS)
            elif not host_allowed(entry["image_url"],CDN[store]):
                fail("unapproved_media_host")
            if entry.get("voice"):
                local_asset(base,entry["voice"],VOICE_EXTENSIONS)
            items.append((row,entry))
        except ValueError as exc:
            skipped[str(exc)]+=1
    return items,dict(skipped)


def atomic_bytes(path, payload):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".ratec-",delete=False) as f:
            tmp=Path(f.name)
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def store_photo(raw, base):
    from PIL import Image, ImageOps
    if not isinstance(raw,bytes) or not 0<len(raw)<=MEDIA_LIMIT:
        fail("invalid_image_size")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>20_000_000:
                fail("unsupported_image")
            im.verify()
        with Image.open(io.BytesIO(raw)) as im:
            result=ImageOps.exif_transpose(im).convert("RGB")
            result.thumbnail((1600,1600),Image.Resampling.LANCZOS)
            out=io.BytesIO();result.save(out,format="JPEG",quality=92)
            payload=out.getvalue()
    except (OSError,ValueError,Image.DecompressionBombError):
        fail("invalid_image")
    digest=hashlib.sha256(payload).hexdigest()
    folder=(base/"verified-media").resolve()
    if not folder.is_relative_to(base):
        fail("invalid_media_directory")
    path=folder/(digest+".jpg")
    # Replace atomically, stripping metadata and never naming by remote input.
    atomic_bytes(path,payload)
    return path.relative_to(base).as_posix()


def check(rows, registry, base, *, reader=None, max_checks=12, validity_hours=8, now=None):
    if not 1<=max_checks<=30 or not 1<=validity_hours<=24:
        raise ValueError("invalid_limits")
    reader=reader or Reader()
    base=Path(base).resolve()
    eligible,skipped=candidates(rows,registry,base)
    reviews,failures=[],Counter(skipped)
    attempted=0
    for row,entry in eligible:
        if attempted>=max_checks:
            failures["check_limit"]+=1
            continue
        attempted+=1
        try:
            found=observe(row,reader)
            checked=datetime.fromisoformat(utc(now))
            if entry.get("photo"):
                photo=local_asset(base,entry["photo"],PHOTO_EXTENSIONS).relative_to(base).as_posix()
            else:
                url=entry["image_url"]
                if url not in found["images"]:
                    fail("approved_image_changed")
                photo=store_photo(reader.image(url,found["store"]),base)
            review={"link_afiliado":found["link"],"verified_price":found["price"],"photo":photo,
                    "checked_at":utc(checked),"valid_until":utc(checked+timedelta(hours=validity_hours)),
                    "rights_confirmed":True,"verification":{"store":found["store"],"item_id":found["item_id"],
                    "title":found["title"],"link":found["link"],"price":found["price"],"old_price":found["old_price"]}}
            if found["old_price"] is not None:
                review["verified_old_price"]=found["old_price"]
            if entry.get("voice"):
                review["voice"]=local_asset(base,entry["voice"],VOICE_EXTENSIONS).relative_to(base).as_posix()
            reviews.append(review)
        except VerificationError as exc:
            failures[str(exc)]+=1
        except (ValueError, OSError, KeyError, TypeError, AttributeError):
            # No raw HTTP errors, token-bearing request headers, or URLs in reports.
            failures["provider_or_media_unavailable"]+=1
    return reviews,{"attempted":attempted,"verified":len(reviews),"skipped":dict(failures)}


def recheck(record, env=None, reader=None):
    """Revalidar preço do vídeo antes de qualquer tentativa de envio real."""
    try:
        row={"link_afiliado":record["link"],"ml_id":record["item_id"],"titulo":record["title"],
             "preco_por":record["price"],"preco_de":record.get("old_price")}
        if approved_product(row)[0]!=record["store"]:
            return False,"verification_mismatch"
        fresh=observe(row,reader or Reader(env))
        if record.get("old_price") is not None and fresh["old_price"]!=record["old_price"]:
            return False,"reference_price_changed"
        return True,None
    except VerificationError as exc:
        return False,str(exc)
    except (ValueError,OSError,KeyError,TypeError,AttributeError):
        return False,"verification_unavailable"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv",required=True,type=Path)
    p.add_argument("--registry",required=True,type=Path)
    p.add_argument("--output",type=Path,help="Manifesto gerado, na mesma pasta do cadastro de mídias")
    p.add_argument("--check",action="store_true",help="Consultar APIs e gerar o manifesto")
    p.add_argument("--prepare",action="store_true",help="Também renderizar e enfileirar; não envia")
    p.add_argument("--root",default="ratec-data",type=Path)
    p.add_argument("--target",action="append",default=[])
    p.add_argument("--privacy",choices=("private","public"),default="private")
    p.add_argument("--made-for-kids",choices=("yes","no"))
    p.add_argument("--limit",type=int,default=3)
    p.add_argument("--max-checks",type=int,default=12)
    p.add_argument("--validity-hours",type=int,default=8)
    p.add_argument("--metrics",type=Path)
    p.add_argument("--narrate",action="store_true")
    p.add_argument("--piper-exe",type=Path)
    p.add_argument("--piper-modelo",type=Path)
    a=p.parse_args()
    try:
        if not 1<=a.limit<=10 or not 1<=a.max_checks<=30 or not 1<=a.validity_hours<=24:
            raise ValueError("invalid_limits")
        if a.prepare and not a.check:
            raise ValueError("prepare_requires_check")
        if a.prepare:
            destinations=[target(x) for x in a.target]
            if not destinations or (any(x[0]=="youtube" for x in destinations) and a.made_for_kids is None):
                raise ValueError("missing_destination_or_audience")
            if bool(a.piper_exe)!=bool(a.piper_modelo):
                raise ValueError("piper_requires_model")
        base=a.registry.resolve().parent
        output=(a.output or base/"reviews-auto.json").resolve()
        if output.parent!=base or output in (a.registry.resolve(),a.csv.resolve()) or output.suffix.lower()!=".json":
            raise ValueError("invalid_output")
        rows,registry=read_inputs(a.csv,a.registry)
        eligible,skipped=candidates(rows,registry,base)
        result={"mode":"check" if a.check else "plan","eligible":len(eligible),"skipped":skipped}
        if a.check:
            reviews,report=check(rows,registry,base,max_checks=a.max_checks,validity_hours=a.validity_hours)
            # Sempre produzir um novo snapshot: falhas não reaproveitam confirmações antigas.
            atomic_bytes(output,json.dumps(reviews,ensure_ascii=False,indent=2).encode())
            result.update(report)
            if a.prepare:
                items,excluded=load_offers(a.csv,output)
                metrics=json.loads(a.metrics.read_text(encoding="utf-8")) if a.metrics else []
                if not isinstance(metrics,list):
                    raise ValueError("invalid_metrics")
                result["batch_skipped"]=excluded
                result["preparation"]=prepare(Queue(a.root),items,a.target,limit=a.limit,records=metrics,
                    privacy=a.privacy,made_for_kids=None if a.made_for_kids is None else a.made_for_kids=="yes",
                    narrate=a.narrate or bool(a.piper_exe),piper=a.piper_exe,model=a.piper_modelo)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (ValueError,OSError) as exc:
        p.exit(2,f"Entrada ou configuração inválida ({type(exc).__name__}); consulte RATEC_VERIFICACAO.md.\n")


if __name__=="__main__":
    raise SystemExit(main())
