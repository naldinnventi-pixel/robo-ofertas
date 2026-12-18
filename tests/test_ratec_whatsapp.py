import base64
import hashlib
import hmac
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet
from ratec_support import Store, now, send_pending
from ratec_whatsapp import make_servers, configured, sending_env, whatsapp_config
from test_ratec_support import wa, fb, CFG

class WhatsAppRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name)/"tickets.sqlite", Fernet.generate_key())
        self.cfg = dict(CFG, app_secret="fake-app-secret-123456789")
        self.admin, self.webhook = make_servers(self.store, self.cfg,0,0)
        self.workers = [threading.Thread(target=x.serve_forever,daemon=True) for x in (self.admin,self.webhook)]
        for w in self.workers: w.start()
    def tearDown(self):
        for s in (self.admin,self.webhook):
            s.shutdown()
            s.server_close()
        for w in self.workers: w.join(5)
        self.tmp.cleanup()
    def request(self,server,path,data=None,headers=None):
        return urlopen(Request(f"http://127.0.0.1:{server.server_port}"+path,data=data,headers=headers or {}),timeout=5)
    def signed(self,payload):
        data = json.dumps(payload).encode()
        sig = "sha256="+hmac.new(self.cfg["app_secret"].encode(),data,hashlib.sha256).hexdigest()
        return data,{"X-Hub-Signature-256":sig}
    def test_webhook_only(self):
        for path in ("/","/admin","/admin/anything","/atendimento","/webhook/"):
            with self.assertRaises(HTTPError) as e: self.request(self.webhook,path)
            self.assertEqual(e.exception.code,404)
        with self.assertRaises(HTTPError) as e: self.request(self.webhook,"/atendimento",b"x")
        self.assertEqual(e.exception.code,404)
        with self.assertRaises(HTTPError) as e: self.request(self.admin,"/webhook")
        self.assertEqual(e.exception.code,404)
    def test_challenge(self):
        query=urlencode({"hub.mode":"subscribe","hub.verify_token":self.cfg["verify_token"],"hub.challenge":"123"})
        with self.request(self.webhook,"/webhook?"+query) as r: self.assertEqual(r.read(),b"123")
        with self.assertRaises(HTTPError) as e: self.request(self.webhook,"/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=123")
        self.assertEqual(e.exception.code,403)
    def test_signed_intake_only_whatsapp(self):
        for payload in (wa(),wa(),fb()):
            data,headers=self.signed(payload)
            with self.request(self.webhook,"/webhook",data,headers) as r: self.assertEqual(r.status,200)
        self.assertEqual(len(self.store.tickets()),1)
        t=self.store.tickets()[0]
        self.assertEqual(t["report"]["case"],"sem_video")
        auth="Basic "+base64.b64encode(("admin:"+self.cfg["admin_password"]).encode()).decode()
        with self.request(self.admin,"/admin/"+t["id"]+"?format=txt",headers={"Authorization":auth}) as r:
            self.assertIn(b"Cliente Teste",r.read())
        with self.assertRaises(HTTPError) as e: self.request(self.webhook,"/admin/"+t["id"],headers={"Authorization":auth})
        self.assertEqual(e.exception.code,404)
    def test_unsigned_and_wrong_account(self):
        data,headers=self.signed(wa())
        with self.assertRaises(HTTPError) as e: self.request(self.webhook,"/webhook",data+b" ",headers)
        self.assertEqual(e.exception.code,403)
        payload=wa()
        payload["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"]="999"
        data,headers=self.signed(payload)
        with self.request(self.webhook,"/webhook",data,headers) as r: self.assertEqual(r.status,200)
        self.assertEqual(self.store.tickets(),[])
    def test_redirection_uses_real_site_without_private_reference(self):
        data,headers=self.signed(wa())
        with self.request(self.webhook,"/webhook",data,headers) as r: self.assertEqual(r.status,200)
        env=sending_env({"RATEC_SUPPORT_SEND_ENABLED":"1","RATEC_SUPPORT_GRAPH_VERSION":"v27.0",
                         "RATEC_SUPPORT_WA_TOKEN":"fake","RATEC_SUPPORT_SITE_URL":"https://wrong.example",
                         "RATEC_SUPPORT_PAGE_TOKEN":"fake-page"})
        calls=[]
        self.assertEqual(send_pending(self.store,whatsapp_config(self.cfg),env,transport=calls.append)["sent"],1)
        text=json.loads(calls[0].data)["text"]["body"]
        self.assertIn("https://rattech.netlify.app/atendimento/",text)
        self.assertNotIn("?ref=",text)
        self.assertNotIn("RATEC_SUPPORT_PAGE_TOKEN",env)
    def test_secret_free_readiness(self):
        checks=configured(self.cfg,{"RATEC_SUPPORT_WA_TOKEN":"sensitive-test","RATEC_SUPPORT_GRAPH_VERSION":"v27.0"})
        self.assertTrue(checks["whatsapp_access_token"])
        self.assertTrue(checks["whatsapp_phone_id"])
        self.assertFalse(checks["real_send_flag"])
        self.assertTrue(all(isinstance(x,bool) for x in checks.values()))
        self.assertNotIn("sensitive-test",json.dumps(checks))

if __name__ == "__main__": unittest.main()
