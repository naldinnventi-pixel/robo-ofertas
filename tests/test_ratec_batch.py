import csv
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock
from PIL import Image

from ratec_batch import load_offers, prepare, price, store_of
from ratec_editor import _intro, HOOKS, INTRO_CARD, PRICE_CARD
from ratec_publish import run_due
from ratec_hub import render
from ratec_queue import Queue, utc

# Use dates relative to current clock so expiry checks work in CI and later runs.
NOW = datetime.now(timezone.utc).replace(hour=9,minute=0,second=0,microsecond=0) + timedelta(days=1)
CHECKED = utc(NOW-timedelta(hours=1))
EXPIRY = utc(NOW+timedelta(hours=20))
LINK = "https://meli.la/example-ratec"


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.csv = self.root/"ofertas.csv"
        self.reviews = self.root/"reviews.json"
        Image.new("RGB",(100,100),"#336677").save(self.root/"produto.jpg")
        self.row = {"titulo":"Produto de teste","categoria":"placas","preco_por":"1.299,90",
                    "preco_de":"1.999,90","link_afiliado":LINK,"ml_id":"MLB1"}
        self.review = {"link_afiliado":LINK,"photo":"produto.jpg","verified_price":"1299.90",
                       "checked_at":CHECKED,"valid_until":EXPIRY,"rights_confirmed":True,
                       "verified_old_price":"1999.90"}
        self.queue = Queue(self.root/"queue")

    def load(self, rows=None, reviews=None):
        with self.csv.open("w",encoding="utf-8",newline="") as fh:
            writer = csv.DictWriter(fh,fieldnames=list(self.row))
            writer.writeheader()
            writer.writerows(rows if rows is not None else [self.row])
        self.reviews.write_text(json.dumps(reviews if reviews is not None else [self.review]),encoding="utf-8")
        return load_offers(self.csv,self.reviews,now=NOW)

    def test_price_parser_precise(self):
        self.assertEqual(str(price("R$ 1.299,90")),"1299.90")
        self.assertEqual(str(price("1.299")),"1299.00")
        for invalid in ("0","NaN","1e2","-1","1.2345","1.2.3"):
            with self.assertRaises(ValueError):
                price(invalid)

    def test_unapproved_or_changed_price_skipped(self):
        items, reasons = self.load(reviews=[])
        self.assertEqual(items,[])
        self.assertEqual(reasons,{"not_reviewed":1})
        items,reasons = self.load(reviews=[{**self.review,"verified_price":"1298.90"}])
        self.assertEqual(items,[])
        self.assertEqual(reasons,{"price_changed":1})

    def test_expired_future_and_null_checks(self):
        for checked,expiry in [(CHECKED,utc(NOW)),(utc(NOW+timedelta(hours=1)),EXPIRY),
                               (None,EXPIRY),(CHECKED,utc(NOW+timedelta(days=2)))]:
            items,reasons = self.load(reviews=[{**self.review,"checked_at":checked,"valid_until":expiry}])
            self.assertEqual(items,[])
            self.assertEqual(sum(reasons.values()),1)

    def test_requires_local_authorized_photo(self):
        for changes in ({"rights_confirmed":False},{"photo":"../not-in-manifest.jpg"},{"photo":"https://example.com/image.jpg"}):
            items, reasons = self.load(reviews=[{**self.review,**changes}])
            self.assertFalse(items)
            self.assertEqual(sum(reasons.values()),1)

    def test_discount_only_from_verified_old_price(self):
        items,_ = self.load()
        self.assertEqual(items[0].discount,35)
        self.assertIn("Link de afiliado",items[0].caption)
        items,_ = self.load(reviews=[{**self.review,"verified_old_price":"2000"}])
        self.assertEqual(items[0].discount,0)
        self.assertNotIn("old_price",items[0].data)
        self.assertNotIn("discount",items[0].data)
        self.assertIn(items[0].data["hook"],("product","price"))

    def test_reject_deceptive_domain(self):
        for link in ("http://meli.la/x","https://meli.la.evil.invalid/x","https://meli.la@evil.invalid/x","https://meli.la:8443/x"):
            with self.assertRaises(ValueError):
                store_of(link)

    def test_dedupe_csv_and_interleave_categories(self):
        r2={**self.row,"link_afiliado":"https://meli.la/two","ml_id":"MLB2"}
        r3={**self.row,"link_afiliado":"https://meli.la/three","ml_id":"MLB3","categoria":"casa"}
        items,skipped=self.load([self.row,self.row,r2,r3],[self.review,{**self.review,"link_afiliado":r2["link_afiliado"]},
                                                         {**self.review,"link_afiliado":r3["link_afiliado"]}])
        self.assertEqual(len(items),3)
        self.assertNotEqual(items[0].category,items[1].category)
        self.assertEqual(skipped["duplicate_offer"],1)

    def test_prepare_no_change_to_csv_and_duplicate_skips_render(self):
        items,_=self.load()
        before=self.csv.read_bytes()
        def stub(item,path,**kwargs):
            path.write_bytes(b"mp4 test bytes")
            return path
        renderer=Mock(side_effect=stub)
        first=prepare(self.queue,items,["telegram:RATEC"],now=NOW,renderer=renderer)
        self.assertEqual(first[0]["status"],"queued")
        self.assertEqual(renderer.call_count,1)
        second=prepare(self.queue,items,["telegram:RATEC"],now=NOW,renderer=renderer)
        self.assertEqual(second[0]["status"],"duplicate_or_no_slot")
        self.assertEqual(renderer.call_count,1)
        self.assertEqual(before,self.csv.read_bytes())
        self.assertEqual(self.queue.counts(),{"queued":1})
        self.assertIn("Válida até",render(self.queue))

    def test_offer_expiry_blocks_live_even_when_credentials_are_set(self):
        items,_=self.load()
        def stub(item,path,**kwargs):
            path.write_bytes(b"mp4 test")
            return path
        first=prepare(self.queue,items,["telegram:RATEC"],now=NOW,renderer=stub,privacy="public")
        job=first[0]["jobs"][0]
        publisher=Mock()
        results=run_due(self.queue,live=True,now=EXPIRY,publisher=publisher,env={})
        self.assertEqual(results[0]["detail"],"offer_expired")
        self.assertEqual(results[0]["state"],"blocked")
        publisher.send.assert_not_called()
        backup=Queue(self.queue.backup(self.root/"backup"))
        self.assertEqual(backup.offer_expiry(job["id"]),EXPIRY)
        self.assertEqual(backup.existing_offer(items[0].key,"telegram:RATEC"),job["id"])

    def test_queue_dedup_by_offer_even_different_media(self):
        item=self.load()[0][0]
        source=self.root/"a.mp4"
        source.write_bytes(b"first media")
        due=utc(NOW+timedelta(hours=3))
        kwargs=dict(rights_confirmed=True,source_key=item.key,expires_at=item.expires_at)
        a=self.queue.enqueue(source,item.title,item.caption,["telegram:RATEC"],due,**kwargs)[0]
        source.write_bytes(b"second media")
        b=self.queue.enqueue(source,item.title,item.caption,["telegram:RATEC"],due,**kwargs)[0]
        self.assertEqual(a["id"],b["id"])
        self.assertFalse(b["created"])
        self.assertEqual(self.queue.counts(),{"queued":1})

    def test_expiry_before_due_rejected(self):
        item=self.load()[0][0]
        source=self.root/"a.mp4"
        source.write_bytes(b"test")
        with self.assertRaisesRegex(ValueError,"expira"):
            self.queue.enqueue(source,item.title,item.caption,["telegram:RATEC"],EXPIRY,
                  rights_confirmed=True,source_key=item.key,expires_at=EXPIRY)

    def test_no_slot_does_not_render(self):
        # At 06:00 BRT, the earliest experimental slot is 12:00 BRT.
        items,_=self.load(reviews=[{**self.review,"valid_until":utc(NOW+timedelta(hours=2))}])
        renderer=Mock()
        r=prepare(self.queue,items,["telegram:RATEC"],now=NOW,renderer=renderer)
        self.assertEqual(r[0]["status"],"duplicate_or_no_slot")
        renderer.assert_not_called()

    def test_creative_hooks_are_different(self):
        images=[_intro("Produto de teste","Loja",None,hook=h,price="R$ 129,90",discount="35") for h in HOOKS]
        self.assertEqual(len({hashlib.sha256(img.tobytes()).hexdigest() for img in images}),3)
        for x,y,w,h in (INTRO_CARD,PRICE_CARD):
            self.assertLessEqual(y+h,1500)


if __name__=="__main__":
    unittest.main()
