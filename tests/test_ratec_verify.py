import csv
import io
import json
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock, patch
from PIL import Image

from ratec_batch import load_offers, prepare
from ratec_publish import run_due
from ratec_queue import Queue, utc
from ratec_verify import Reader, observe, check, candidates, recheck, main, atomic_bytes, host_allowed, api_price

NOW = datetime.now(timezone.utc).replace(hour=9,minute=0,second=0,microsecond=0)+timedelta(days=1)
ML_LINK = "https://meli.la/ratec-exemplo"
SHOPEE_LINK = "https://shope.ee/ratec-exemplo"
IMG = "https://http2.mlstatic.com/test.jpg"


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.csv=self.root/"ofertas.csv"
        self.registry=self.root/"registry.json"
        self.manifest=self.root/"reviews-auto.json"
        self.row={"titulo":"Produto de teste","categoria":"placas","preco_por":"1299.90",
                  "preco_de":"1999.90","link_afiliado":ML_LINK,"ml_id":"MLB123","cupom":""}
        self.approval={"product_id":"MLB123","link_afiliado":ML_LINK,
                       "photo":"produto.jpg","rights_confirmed":True}
        Image.new("RGB",(200,150),"#225588").save(self.root/"produto.jpg")
        self.item={"id":"MLB123","site_id":"MLB","title":"Produto de teste","status":"active",
                   "condition":"new","available_quantity":5,"currency_id":"BRL",
                   "pictures":[{"secure_url":IMG}],"variations":[]}
        self.sale={"currency_id":"BRL","amount":1299.90,"regular_amount":1999.90}
        self.reader=Mock()
        self.reader.mercado_livre.return_value=(self.item,self.sale)
        self.sh_row={**self.row,"ml_id":"shp_44","link_afiliado":SHOPEE_LINK}
        self.node={"itemId":44,"productName":"Produto de teste","priceMin":"1299.90","priceMax":"1299.90",
                   "offerLink":SHOPEE_LINK,"imageUrl":"https://down-br.img.susercontent.com/example"}
        self.reader.shopee.return_value=self.node

    def write_inputs(self,rows=None,approvals=None):
        with self.csv.open("w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(self.row));w.writeheader();w.writerows(rows or [self.row])
        self.registry.write_text(json.dumps(approvals if approvals is not None else [self.approval]),encoding="utf-8")

    def verified(self, row=None, approval=None, **kw):
        row=row or self.row
        approval=approval or self.approval
        return check([row],{(row["ml_id"],row["link_afiliado"]):approval},self.root,
                     reader=self.reader,now=NOW,validity_hours=20,**kw)

    def test_api_decimal_never_interprets_fraction_as_thousands(self):
        with self.assertRaisesRegex(ValueError,"invalid_remote_price"):
            api_price("1.299")
        self.assertEqual(str(api_price("1299.900000")),"1299.90")
        with self.assertRaisesRegex(ValueError,"invalid_remote_price"):
            api_price("1.299,90")

    def test_ml_verified_price_and_reference(self):
        reviews,report=self.verified()
        self.assertEqual(report["verified"],1)
        self.assertEqual(reviews[0]["verified_price"],"1299.90")
        self.assertEqual(reviews[0]["verified_old_price"],"1999.90")
        self.assertEqual(reviews[0]["verification"]["item_id"],"MLB123")
        self.assertEqual(reviews[0]["valid_until"],utc(NOW+timedelta(hours=20)))

    def test_ml_price_changed_fails_closed(self):
        self.sale["amount"]=1300
        reviews,report=self.verified()
        self.assertFalse(reviews)
        self.assertEqual(report["skipped"],{"price_changed":1})

    def test_ml_status_stock_variants_identity_currency_rejected(self):
        for updates,reason in (({"status":"paused"},"inactive_or_not_new"),({"available_quantity":0},"stock_not_confirmed"),
                               ({"variations":[{"id":1}]},"ambiguous_variations"),({"id":"MLB999"},"product_identity_mismatch"),
                               ({"currency_id":"USD"},"currency_mismatch"),({"title":"Outro produto"},"title_changed")):
            with self.subTest(reason=reason):
                reader=Mock()
                reader.mercado_livre.return_value=({**self.item,**updates},self.sale)
                with self.assertRaisesRegex(ValueError,reason):
                    observe(self.row,reader)

    def test_ml_no_unverified_reference_price(self):
        self.sale["regular_amount"]=1899
        reviews,_=self.verified()
        self.assertNotIn("verified_old_price",reviews[0])
        self.assertIsNone(reviews[0]["verification"]["old_price"])

    def test_shopee_exact_offer_only_no_inferred_reference(self):
        approval={**self.approval,"product_id":"shp_44","link_afiliado":SHOPEE_LINK}
        reviews,report=self.verified(self.sh_row,approval)
        self.assertEqual(report["verified"],1)
        self.assertNotIn("verified_old_price",reviews[0])
        self.assertEqual(reviews[0]["verification"]["store"],"Shopee")
        self.node["priceMax"]="1399.90"
        reviews,report=self.verified(self.sh_row,approval)
        self.assertFalse(reviews)
        self.assertEqual(report["skipped"],{"ambiguous_price_range":1})

    def test_shopee_reject_unmatched_link(self):
        self.node["offerLink"]="https://shope.ee/other"
        with self.assertRaisesRegex(ValueError,"product_link_mismatch"):
            observe(self.sh_row,self.reader)

    def test_coupons_and_unauthorized_media_do_not_query(self):
        a,b=self.verified({**self.row,"cupom":"TESTE"})
        self.assertEqual(b["skipped"],{"coupon_requires_manual_review":1})
        a,b=self.verified(approval={**self.approval,"rights_confirmed":False})
        self.assertEqual(b["attempted"],0)
        self.reader.mercado_livre.assert_not_called()

    def test_registry_latest_csv_row_selected(self):
        key=("MLB123",ML_LINK)
        items,report=candidates([self.row,{**self.row,"preco_por":"1200.00"}],{key:self.approval},self.root)
        self.assertEqual(items[0][0]["preco_por"],"1200.00")
        self.assertEqual(report,{"duplicate_csv":1})

    def test_remote_image_must_match_provider_and_authorization(self):
        approval={k:v for k,v in self.approval.items() if k!="photo"}
        approval["image_url"]=IMG
        raw=io.BytesIO()
        Image.new("RGB",(150,100),"#779922").save(raw,format="PNG")
        self.reader.image.return_value=raw.getvalue()
        reviews,report=self.verified(approval=approval)
        self.assertEqual(report["verified"],1)
        path=self.root/reviews[0]["photo"]
        self.assertTrue(path.is_file())
        with Image.open(path) as img:
            self.assertEqual(img.format,"JPEG")
        self.reader.image.assert_called_once_with(IMG,"Mercado Livre")
        self.reader.image.reset_mock()
        approval["image_url"]="https://http2.mlstatic.com/another.jpg"
        reviews,report=self.verified(approval=approval)
        self.assertEqual(report["skipped"],{"approved_image_changed":1})
        self.reader.image.assert_not_called()

    def test_reject_ssrf_like_hosts_and_no_rights(self):
        for url in ("https://mlstatic.com.evil.test/x","https://mlstatic.com@evil.test/x",
                    "http://http2.mlstatic.com/x","https://http2.mlstatic.com:123/x",
                    "https://127.0.0.1/x","https://http2.mlstatic.com/x#fragment"):
            self.assertFalse(host_allowed(url,("mlstatic.com",)))
        self.assertTrue(host_allowed(IMG,("mlstatic.com",)))

    def test_errors_sanitized_and_limit(self):
        self.reader.mercado_livre.side_effect=OSError("secret=DO_NOT_PRINT")
        rows=[{**self.row,"ml_id":"MLB"+str(x),"link_afiliado":f"https://meli.la/{x}"} for x in range(4)]
        registry={(r["ml_id"],r["link_afiliado"]):{**self.approval,"product_id":r["ml_id"],"link_afiliado":r["link_afiliado"]} for r in rows}
        reviews,report=check(rows,registry,self.root,reader=self.reader,max_checks=2,now=NOW)
        self.assertEqual(report["attempted"],2)
        self.assertEqual(report["skipped"],{"provider_or_media_unavailable":2,"check_limit":2})
        self.assertNotIn("DO_NOT_PRINT",json.dumps(report))

    def test_plan_no_calls_no_files(self):
        self.write_inputs()
        with patch("sys.argv",["ratec_verify.py","--csv",str(self.csv),"--registry",str(self.registry)]),patch("ratec_verify.Reader") as reader,patch("builtins.print"):
            self.assertEqual(main(),0)
        reader.assert_not_called()
        self.assertFalse(self.manifest.exists())

    def test_check_generates_snapshot_and_clears_stale_manifest(self):
        self.write_inputs()
        atomic_bytes(self.manifest,b'[{"stale":"previous"}]')
        with patch("sys.argv",["ratec_verify.py","--csv",str(self.csv),"--registry",str(self.registry),"--check"]),patch("ratec_verify.Reader",return_value=self.reader),patch("builtins.print"):
            self.assertEqual(main(),0)
        self.assertEqual(len(json.loads(self.manifest.read_text())),1)
        self.sale["amount"]=10
        with patch("sys.argv",["ratec_verify.py","--csv",str(self.csv),"--registry",str(self.registry),"--check"]),patch("ratec_verify.Reader",return_value=self.reader),patch("builtins.print"):
            self.assertEqual(main(),0)
        self.assertEqual(json.loads(self.manifest.read_text()),[])

    def test_price_and_reference_recheck(self):
        reviews,_=self.verified()
        record=reviews[0]["verification"]
        self.assertEqual(recheck(record,reader=self.reader),(True,None))
        self.sale["regular_amount"]=1899
        self.assertEqual(recheck(record,reader=self.reader),(False,"reference_price_changed"))
        self.sale["amount"]=1300
        self.assertEqual(recheck(record,reader=self.reader),(False,"price_changed"))

    def test_manifest_batch_queue_backup_and_live_blocked(self):
        self.write_inputs()
        reviews,_=self.verified()
        atomic_bytes(self.manifest,json.dumps(reviews).encode())
        items,skipped=load_offers(self.csv,self.manifest,now=NOW)
        self.assertEqual(len(items),1)
        self.assertFalse(skipped)
        def stub(offer,path,**kw):
            path.write_bytes(b"fake mp4")
            return path
        q=Queue(self.root/"queue")
        result=prepare(q,items,["telegram:RATEC"],privacy="public",now=NOW,renderer=stub)
        jid=result[0]["jobs"][0]["id"]
        self.assertEqual(q.offer_verification(jid),reviews[0]["verification"])
        restored=Queue(q.backup(self.root/"backup"))
        self.assertEqual(restored.offer_verification(jid),reviews[0]["verification"])
        env={"RATEC_LIVE_TARGETS":"telegram:RATEC","RATEC_TELEGRAM_RATEC_TOKEN":"123:FAKE",
             "RATEC_TELEGRAM_RATEC_CHAT_ID":"-100"}
        publisher=Mock()
        self.sale["amount"]=1300
        verifier=Mock(side_effect=lambda record,env:recheck(record,reader=self.reader))
        due=result[0]["jobs"][0]["due"]
        dry=run_due(q,live=False,now=due,publisher=publisher,verifier=verifier)
        self.assertEqual(dry[0]["state"],"dry_run")
        verifier.assert_not_called()
        live=run_due(q,live=True,now=due,env=env,publisher=publisher,verifier=verifier)
        self.assertEqual(live[0]["detail"],"price_changed")
        publisher.send.assert_not_called()
        self.assertEqual(q.counts(),{"blocked":1})

    def test_live_recheck_success_and_missing_credentials(self):
        self.write_inputs()
        reviews,_=self.verified()
        atomic_bytes(self.manifest,json.dumps(reviews).encode())
        items,_=load_offers(self.csv,self.manifest,now=NOW)
        def stub(offer,path,**kw):
            path.write_bytes(b"fake mp4")
            return path
        q=Queue(self.root/"queue")
        jobs=prepare(q,items,["telegram:RATEC","telegram:SECOND"],privacy="public",now=NOW,renderer=stub)[0]["jobs"]
        env={"RATEC_LIVE_TARGETS":"telegram:RATEC,telegram:SECOND","RATEC_TELEGRAM_RATEC_TOKEN":"123:FAKE",
             "RATEC_TELEGRAM_RATEC_CHAT_ID":"-100","RATEC_TELEGRAM_SECOND_TOKEN":"456:FAKE",
             "RATEC_TELEGRAM_SECOND_CHAT_ID":"-101"}
        publisher=Mock()
        publisher.send.return_value=("published","telegram_silent","test-id")
        # Default verifier requires real price API credentials, so no network or sending.
        first=run_due(q,live=True,env=env,now=jobs[0]["due"],publisher=publisher,limit=1)
        self.assertEqual(first[0]["detail"],"missing_ml_token")
        publisher.send.assert_not_called()
        # Separate remaining job with a simulated, positive confirmation.
        second=run_due(q,live=True,env=env,now=jobs[0]["due"],publisher=publisher,
                       verifier=lambda record, env:recheck(record,reader=self.reader))
        self.assertEqual(second[0]["state"],"published")
        publisher.send.assert_called_once()

    def test_tampered_verification_is_rejected_by_batch(self):
        self.write_inputs()
        reviews,_=self.verified()
        reviews[0]["verification"]["item_id"]="MLB999"
        atomic_bytes(self.manifest,json.dumps(reviews).encode())
        items,skipped=load_offers(self.csv,self.manifest,now=NOW)
        self.assertEqual(items,[])
        self.assertEqual(skipped,{"verification_mismatch":1})

    def test_missing_credentials_no_network(self):
        opening=Mock()
        reader=Reader(env={},opener=opening)
        with self.assertRaisesRegex(ValueError,"missing_ml_token"):
            reader.mercado_livre("MLB123")
        with self.assertRaisesRegex(ValueError,"missing_shopee_credentials"):
            reader.shopee("shp_44","Produto")
        opening.open.assert_not_called()

    def test_official_requests_and_signed_body(self):
        reader=Reader(env={"RATEC_ML_ACCESS_TOKEN":"token-fake","SHOPEE_APP_ID":"fake","SHOPEE_SECRET":"fake-secret"},clock=lambda:123)
        with patch.object(reader,"json",side_effect=[self.item,self.sale]) as get:
            reader.mercado_livre("MLB123")
            self.assertEqual(get.call_args_list[0].args[0],"https://api.mercadolibre.com/items/MLB123")
            self.assertTrue(get.call_args_list[1].args[0].endswith("/sale_price?context=channel_marketplace"))
        with patch.object(reader,"json",return_value={"data":{"productOfferV2":{"nodes":[self.node]}}}) as post:
            self.assertEqual(reader.shopee("shp_44",'Produto " teste'),self.node)
            kwargs=post.call_args.kwargs
            body=json.loads(kwargs["data"])["query"]
            self.assertIn('Produto \\" teste',body)
            self.assertIn("Signature=",kwargs["headers"]["Authorization"])


if __name__=="__main__":
    unittest.main()
