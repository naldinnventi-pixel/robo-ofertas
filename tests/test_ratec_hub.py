import json
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ratec_hub import main, render
from ratec_publish import Publisher, run_due, safe_url
from ratec_queue import Queue, target, utc
from ratec_schedule import next_slot, suggest_hours

NOW = "2026-12-18T19:00:00-03:00"
PAST = "2026-12-18T18:00:00-03:00"
FUTURE = "2026-12-18T20:00:00-03:00"


class Fake:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def request(self, method, url, headers=None, data=None):
        self.calls.append((method, url, headers, data))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        h, body = response
        return h, json.dumps(body).encode() if body is not None else b""


class HubTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.queue = Queue(self.root / "queue")
        self.video = self.root / "video.mp4"
        self.video.write_bytes(b"fixture media bytes; never send externally")

    def add(self, targets=("telegram:RATEC",), due=PAST, **kw):
        opts = dict(rights_confirmed=True, privacy="public", made_for_kids=False)
        opts.update(kw)
        return self.queue.enqueue(self.video, '<Produto & preço>', "Promoção teste", targets, due, **opts)

    def test_produce_queues_only_local_render_and_removes_urls(self):
        source = self.root / "offer.json"
        source.write_text(json.dumps({"title":"Produto","price":10,"imagem":"https://example.invalid/a.jpg"}),encoding="utf-8")
        photo = self.root / "photo.jpg"
        def render_stub(data, output, **kw):
            self.assertNotIn("imagem", data)
            self.assertEqual(kw["photo"], photo)
            output.write_bytes(b"test rendered media")
            return output
        args = ["ratec_hub.py","--root",str(self.queue.root),"produce","--input",str(source),
                "--foto",str(photo),"--title","teste","--target","youtube:RATEC","--made-for-kids","no",
                "--at",PAST,"--rights-confirmed"]
        with patch("sys.argv",args), patch("ratec_local.produzir",side_effect=render_stub), redirect_stdout(StringIO()):
            self.assertEqual(main(),0)
        self.assertEqual(self.queue.counts(),{"queued":1})
        self.assertEqual(self.queue.video(self.queue.list()[0]).read_bytes(),b"test rendered media")

    def test_timezone_validation(self):
        self.assertEqual(utc(NOW), "2026-12-18T22:00:00+00:00")
        with self.assertRaises(ValueError):
            utc("2026-12-18T19:00")
        with self.assertRaises(ValueError):
            target("telegram:../../x")

    def test_dedup_and_snapshot(self):
        first = self.add(("telegram:RATEC","youtube:RATEC","telegram:ratec"))
        second = self.add(("telegram:RATEC",))
        self.assertEqual(len(first), 2)
        self.assertFalse(second[0]["created"])
        self.assertEqual(first[0]["id"],second[0]["id"])
        job = self.queue.list()[0]
        self.video.write_bytes(b"new data")
        self.assertNotEqual(self.queue.video(job).read_bytes(),self.video.read_bytes())
        self.assertEqual(Queue(self.queue.root).counts(),{"queued":2})

    def test_rights_and_child_classification_required(self):
        with self.assertRaises(ValueError):
            self.add(rights_confirmed=False)
        with self.assertRaises(ValueError):
            self.add(("youtube:RATEC",), made_for_kids=None)
        self.assertEqual(self.queue.list(),[])

    def test_dry_run_no_mutations_or_network(self):
        self.add()
        self.add(("youtube:RATEC",), due=FUTURE)
        fake = Fake()
        result = run_due(self.queue,env={},now=NOW,publisher=Publisher(fake))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["state"],"dry_run")
        self.assertEqual(self.queue.counts(),{"queued":2})
        self.assertEqual(fake.calls,[])

    def test_concurrent_claim_single_winner(self):
        jid = self.add()[0]["id"]
        with ThreadPoolExecutor(max_workers=6) as pool:
            claimed = list(pool.map(lambda _: self.queue.claim(jid,NOW),range(6)))
        self.assertEqual(sum(x is not None for x in claimed),1)

    def test_missing_credentials_and_retry(self):
        jid = self.add()[0]["id"]
        fake = Fake()
        result = run_due(self.queue,live=True,env={},now=NOW,publisher=Publisher(fake))
        self.assertEqual(result[0]["detail"],"target_not_enabled")
        self.assertEqual(fake.calls,[])
        self.queue.retry_blocked(jid)
        self.assertEqual(self.queue.counts(),{"queued":1})

    def test_public_consent(self):
        self.add(privacy="private")
        fake = Fake()
        r = run_due(self.queue,live=True,env=self.env("telegram"),now=NOW,publisher=Publisher(fake))
        self.assertEqual(r[0]["detail"],"public_delivery_not_authorized")
        self.assertFalse(fake.calls)

    def test_tampered_snapshot_blocks(self):
        self.add()
        self.queue.video(self.queue.list()[0]).write_bytes(b"tampered")
        fake = Fake()
        r = run_due(self.queue,live=True,env=self.env("telegram"),now=NOW,publisher=Publisher(fake))
        self.assertEqual(r[0]["detail"],"invalid_media")
        self.assertFalse(fake.calls)

    def test_backup_restores_jobs_and_media(self):
        self.add()
        destination = self.root / "backup"
        self.queue.backup(destination)
        copied = Queue(destination)
        self.assertEqual(copied.list(),self.queue.list())
        self.assertEqual(copied.video(copied.list()[0]).read_bytes(),self.video.read_bytes())
        with self.assertRaises(ValueError):
            self.queue.backup(destination)

    def test_schedule_learns_from_sufficient_samples(self):
        records = [
            {"destination":"telegram:RATEC","published_at":f"2026-12-{day:02}T09:00:00-03:00","views":500}
            for day in (1,2,3)]
        records.append({"destination":"telegram:RATEC","published_at":NOW,"views":999999})
        self.assertEqual(suggest_hours(records,"telegram:RATEC"),((9,),"historical_median"))
        self.assertEqual(suggest_hours([],"telegram:RATEC")[1],"experimental")
        self.add(due=FUTURE)
        self.assertEqual(next_slot(self.queue,"telegram:RATEC",now=NOW)[0],"2026-12-19T15:00:00+00:00")

    def test_dashboard_escapes_and_filters(self):
        self.add()
        page = render(self.queue)
        self.assertIn("&lt;Produto &amp; preço&gt;",page)
        self.assertNotIn("<Produto & preço>",page)
        self.assertNotIn("&lt;Produto",render(self.queue,platform="youtube"))

    def test_recovery_never_requeues_uncertain(self):
        jid = self.add()[0]["id"]
        self.queue.claim(jid, NOW)
        self.assertEqual(self.queue.recover(now="2026-12-18T22:01:00-03:00"),1)
        self.assertEqual(self.queue.list()[0]["state"],"needs_review")
        with self.assertRaises(ValueError):
            self.queue.retry_blocked(jid)
        self.assertEqual(run_due(self.queue,now="2026-12-19T00:00:00-03:00"),[])

    @staticmethod
    def env(p):
        return {"RATEC_LIVE_TARGETS":p+":RATEC","RATEC_"+p.upper()+"_RATEC_TOKEN":
                "123:FAKE" if p=="telegram" else "fake-access-token",
                "RATEC_TELEGRAM_RATEC_CHAT_ID":"-1001","RATEC_INSTAGRAM_RATEC_ID":"11",
                "RATEC_FACEBOOK_RATEC_ID":"22","RATEC_META_GRAPH_VERSION":"v99.0"}

    def send(self,p,*responses,**kw):
        self.add((p+":RATEC",), **kw)
        fake = Fake(*responses)
        result = run_due(self.queue,live=True,env=self.env(p),now=NOW,publisher=Publisher(fake,sleep=lambda _:None))
        return result[0],fake.calls

    def test_telegram_silent_and_no_repeat(self):
        r,c = self.send("telegram",({},{"ok":True,"result":{"message_id":42}}))
        self.assertEqual(r["state"],"published")
        self.assertIn(b'disable_notification"\r\n\r\ntrue',c[0][3])
        self.assertEqual(run_due(self.queue,live=True,now=NOW),[])
        self.assertNotIn("123:FAKE",json.dumps(self.queue.list()))

    def test_tiktok_inbox_only(self):
        r,c = self.send("tiktok",({},{"data":{"publish_id":"v1","upload_url":"https://open-upload.tiktokapis.com/upload/x"},"error":{"code":"ok"}}),({},None))
        self.assertEqual(r["state"],"submitted")
        self.assertIn("/inbox/",c[0][1])
        self.assertEqual(c[1][0],"PUT")

    def test_youtube_private_made_for_kids_status(self):
        r,c = self.send("youtube",({"Location":"https://www.googleapis.com/upload/x"},None),({},{"id":"v1"}),privacy="private",made_for_kids=True)
        self.assertEqual(r["state"],"submitted")
        status = json.loads(c[0][3])["status"]
        self.assertEqual(status,{"privacyStatus":"private","selfDeclaredMadeForKids":True})

    def test_ig_container_process_publish(self):
        r,c = self.send("instagram",({},{"id":"123","uri":"https://rupload.facebook.com/video/x"}),({},{"success":True}),({},{"status_code":"IN_PROGRESS"}),({},{"status_code":"FINISHED"}),({},{"id":"321"}))
        self.assertEqual(r["state"],"published")
        self.assertTrue(c[-1][1].endswith("/media_publish"))

    def test_fb_reel_processing(self):
        r,c = self.send("facebook",({},{"video_id":"123","upload_url":"https://rupload.facebook.com/video/x"}),({},{"success":True}),({},{"success":True}))
        self.assertEqual(r["state"],"submitted")
        self.assertIn(b"upload_phase=finish",c[-1][3])

    def test_bad_upload_host_or_timeout_needs_review(self):
        r,c = self.send("tiktok",({},{"data":{"publish_id":"v1","upload_url":"https://attacker.invalid/upload"}}))
        self.assertEqual(r["state"],"needs_review")
        self.assertEqual(len(c),1)
        self.assertEqual(self.queue.list()[0]["remote_id"],"v1")
        for url in ("http://www.googleapis.com/x","https://www.googleapis.com@bad.test/x","https://www.googleapis.com:443/x"):
            with self.assertRaises(ValueError):
                safe_url(url,"www.googleapis.com")

    def test_timeout_does_not_leak_token_or_retry(self):
        r,c = self.send("telegram",TimeoutError("secret=123:FAKE"))
        self.assertEqual(r["state"],"needs_review")
        self.assertNotIn("123:FAKE",json.dumps(self.queue.list()))
        self.assertEqual(run_due(self.queue,live=True,now=NOW),[])


if __name__ == "__main__":
    unittest.main()
