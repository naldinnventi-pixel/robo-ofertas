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
from ratec_support import Store, SupportServer, parse_events, is_sig_valid, now, report, send_pending, send_owner_alerts
from ratec_support_kb import triage

CFG = dict(app_secret="test-secret", wa_account="123", page_account="456",
           admin_password="test-password-only-123456789", verify_token="test-verify-token-only-123456789")
def wa(mid="wamid.1", body="Notebook liga, mas não dá vídeo", occurred=None):
    return {"object":"whatsapp_business_account", "entry":[{"changes":[{"field":"messages","value":{
        "metadata":{"phone_number_id":"123"}, "contacts":[{"wa_id":"111","profile":{"name":"Cliente Teste"}}],
        "messages":[{"id":mid,"from":"111","timestamp":str(now() if occurred is None else occurred),"type":"text","text":{"body":body}}]}}]}]}
def fb(mid="fb.1", body="Quero um sistema para padaria", echo=False):
    return {"object":"page","entry":[{"id":"456","messaging":[{"sender":{"id":"222"},"recipient":{"id":"456"},
       "timestamp":now()*1000,"message":{"mid":mid,"text":body,"is_echo":echo}}]}]}
def events(p):
    return list(parse_events(p, CFG["wa_account"], CFG["page_account"]))

class SupportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"test.sqlite"
        self.store = Store(self.path, Fernet.generate_key())
    def tearDown(self):
        self.tmp.cleanup()
    def test_bakery(self):
        r=triage("Quero sistema de padaria")
        self.assertEqual(r["case"],"padaria")
        self.assertTrue(any("estoque" in a for a in r["actions"]))
    def test_video(self):
        r=triage("O notebook liga mas não dá vídeo")
        self.assertEqual(r["case"],"sem_video")
        self.assertTrue(any("monitor externo" in a for a in r["actions"]))
    def test_unknown(self):
        self.assertEqual(triage("Oi, tudo bem?")["case"],"geral")
    def test_other_cases(self):
        for s, k in [("windows não inicia", "boot"),("notebook não carrega","energia"),
                     ("wifi caindo","rede"),("computador lento","desempenho"),("criar aplicativo","software")]:
            self.assertEqual(triage(s)["case"],k)
    def test_whatsapp(self):
        e=events(wa())[0]
        self.assertEqual(e["name"],"Cliente Teste")
        self.assertEqual(e["channel"],"whatsapp")
        self.assertEqual(e["occurred"],now())
    def test_messenger_and_echo(self):
        self.assertEqual(events(fb())[0]["channel"],"facebook")
        self.assertEqual(events(fb(echo=True)),[])
    def test_wrong_account(self):
        self.assertEqual(list(parse_events(wa(),"999","456")),[])
        self.assertEqual(list(parse_events(fb(),"123","999")),[])
    def test_signature(self):
        raw=json.dumps(wa()).encode()
        sig="sha256="+hmac.new(CFG["app_secret"].encode(),raw,hashlib.sha256).hexdigest()
        self.assertTrue(is_sig_valid(CFG["app_secret"],raw,sig))
        self.assertFalse(is_sig_valid(CFG["app_secret"],raw+b" ",sig))
        self.assertFalse(is_sig_valid("",raw,sig))
    def test_dedup_and_append(self):
        t=self.store.inbound(events(wa())[0])
        self.assertIsNone(self.store.inbound(events(wa())[0]))
        self.assertEqual(self.store.inbound(events(wa("wamid.2","Testei HDMI"))[0]),t)
        self.assertEqual(len(self.store.tickets()),1)
        self.assertEqual(len(self.store.tickets(t)[0]["descriptions"]),2)
        self.assertEqual(len(self.store.pending()),1)
    def test_encryption(self):
        t=self.store.inbound(events(wa())[0])
        self.assertIn("Cliente Teste", report(self.store.tickets(t)[0]))
        self.assertNotIn(b"Cliente Teste",self.path.read_bytes())
        self.assertNotIn(b"Notebook",self.path.read_bytes())
    def test_form_attach(self):
        t=self.store.inbound(events(fb())[0])
        ref=self.store.tickets(t)[0]["ref"]
        self.assertEqual(t,self.store.form("Maria","", "Padaria precisa de estoque",ref))
        d=self.store.tickets(t)[0]
        self.assertEqual(d["name"],"Maria")
        self.assertEqual(d["report"]["case"],"padaria")
    def test_invalid_ref_and_expired(self):
        with self.assertRaises(ValueError):
            self.store.form("Maria","","Quero ajuda","fake")
        t=self.store.inbound(events(fb())[0])
        ref=self.store.tickets(t)[0]["ref"]
        with self.store.db() as db:
            db.execute("UPDATE tickets SET expires=0 WHERE id=?",(t,))
        with self.assertRaises(ValueError):
            self.store.form("Maria","","Quero ajuda",ref)
    def test_site_and_resolve(self):
        t=self.store.form("José","","Preciso de um aplicativo")
        self.assertEqual(self.store.tickets(t)[0]["channel"],"site")
        self.store.resolve(t)
        self.assertEqual(self.store.tickets(t)[0]["status"],"resolvido")
        self.assertEqual(self.store.pending(),[])
    def test_resolved_new_contact(self):
        t=self.store.inbound(events(wa())[0])
        self.store.resolve(t)
        new=self.store.inbound(events(wa("wamid.2"))[0])
        self.assertNotEqual(t,new)
    def test_send_disabled(self):
        self.store.inbound(events(wa())[0])
        with self.assertRaises(ValueError):
            send_pending(self.store,CFG,{})
        self.assertEqual(len(self.store.pending()),1)
    def env(self):
        return {"RATEC_SUPPORT_SEND_ENABLED":"1","RATEC_SUPPORT_SITE_URL":"https://ratec.example",
                "RATEC_SUPPORT_GRAPH_VERSION":"v25.0","RATEC_SUPPORT_WA_TOKEN":"fake","RATEC_SUPPORT_PAGE_TOKEN":"fake"}
    def test_mock_send_and_no_duplicate(self):
        self.store.inbound(events(wa())[0])
        self.store.inbound(events(fb())[0])
        calls=[]
        r=send_pending(self.store,CFG,self.env(),transport=calls.append)
        self.assertEqual(r["sent"],2)
        self.assertEqual(len(calls),2)
        payload=[json.loads(x.data) for x in calls]
        self.assertTrue(any(p.get("messaging_product")=="whatsapp" for p in payload))
        self.assertTrue(any(p.get("messaging_type")=="RESPONSE" for p in payload))
        self.assertIn("/atendimento?ref=",str(payload))
        self.assertEqual(send_pending(self.store,CFG,self.env(),transport=calls.append)["sent"],0)
    def test_expired_send(self):
        self.store.inbound(events(wa(occurred=now()-86400))[0])
        calls=[]
        self.assertEqual(send_pending(self.store,CFG,self.env(),transport=calls.append)["expired"],1)
        self.assertEqual(calls,[])
    def test_ambiguous_send_not_retried(self):
        self.store.inbound(events(wa())[0])
        def fail(_): raise TimeoutError()
        self.assertEqual(send_pending(self.store,CFG,self.env(),transport=fail)["review"],1)
        self.assertEqual(self.store.pending(),[])
    def test_missing_token(self):
        self.store.inbound(events(wa())[0])
        env=self.env(); del env["RATEC_SUPPORT_WA_TOKEN"]
        self.assertEqual(send_pending(self.store,CFG,env)["missing"],1)
        self.assertEqual(len(self.store.pending()),1)
    def test_tampered_url(self):
        env=self.env(); env["RATEC_SUPPORT_SITE_URL"]="https://user:secret@ratec.example"
        with self.assertRaises(ValueError):
            send_pending(self.store,CFG,env)
    def test_private_owner_alert(self):
        ticket=self.store.inbound(events(wa())[0])
        env={"RATEC_SUPPORT_OWNER_ALERTS_ENABLED":"1","RATEC_SUPPORT_OWNER_BOT_TOKEN":"123:mock-token",
             "RATEC_SUPPORT_OWNER_CHAT_ID":"999","RATEC_SUPPORT_SITE_URL":"https://ratec.example"}
        calls=[]
        self.assertEqual(send_owner_alerts(self.store,env,transport=calls.append)["sent"],1)
        payload=json.loads(calls[0].data)
        self.assertIn(ticket,payload["text"])
        self.assertNotIn("Cliente Teste",payload["text"])
        self.assertNotIn("Notebook",payload["text"])
        self.assertEqual(send_owner_alerts(self.store,env,transport=calls.append)["sent"],0)
        self.store.inbound(events(wa("wamid.2","Atualização"))[0])
        self.assertEqual(send_owner_alerts(self.store,env,transport=calls.append)["sent"],1)
    def test_owner_alert_default_disabled(self):
        self.store.inbound(events(wa())[0])
        with self.assertRaises(ValueError):
            send_owner_alerts(self.store,{})
    def site_body(self):
        return ("RATTECH | Atendimento pelo site\nNome informado: Cliente da Padaria\n"
                "Serviço: Sistema, site ou aplicativo\nContexto: Padaria\n"
                "Prazo: Nos próximos dias\nDescrição: Quero um sistema de padaria com estoque.")
    def test_site_handoff_creates_report_without_redirect(self):
        e=events(wa(body=self.site_body()))[0]
        self.assertTrue(e["site_intake"])
        t=self.store.inbound(e)
        ticket=self.store.tickets(t)[0]
        self.assertEqual(ticket["name"],"Cliente da Padaria")
        self.assertEqual(ticket["origin"],"site_whatsapp")
        self.assertEqual(ticket["report"]["case"],"padaria")
        self.assertEqual(self.store.pending(),[])
        self.assertIn("formulário RATTECH",report(ticket))
        self.assertIsNone(self.store.inbound(e))
    def test_site_handoff_updates_open_whatsapp_ticket(self):
        t=self.store.inbound(events(wa())[0])
        self.assertEqual(len(self.store.pending()),1)
        ev=events(wa("wamid.2",self.site_body()))[0]
        self.assertEqual(self.store.inbound(ev),t)
        self.assertEqual(self.store.pending(),[])
        self.store.inbound(events(wa("wamid.3","Obrigado, podemos conversar?"))[0])
        self.assertEqual(self.store.tickets(t)[0]["name"],"Cliente da Padaria")
    def test_incomplete_site_text_is_not_recognized(self):
        ev=events(wa(body="RATTECH | Atendimento pelo site\nNome informado: Nome"))[0]
        self.assertFalse(ev["site_intake"])
        self.store.inbound(ev)
        self.assertEqual(len(self.store.pending()),1)
    def test_public_site_redirect_has_no_bearer_reference(self):
        t=self.store.inbound(events(wa())[0])
        env=self.env()
        env.update(RATEC_SUPPORT_SITE_URL="https://rattech.netlify.app", RATEC_SUPPORT_INTAKE_MODE="whatsapp_handoff")
        calls=[]
        self.assertEqual(send_pending(self.store,CFG,env,transport=calls.append)["sent"],1)
        body=json.loads(calls[0].data)["text"]["body"]
        self.assertIn("https://rattech.netlify.app/atendimento/",body)
        self.assertNotIn(self.store.tickets(t)[0]["ref"],body)
        self.assertNotIn("?ref=",body)
    def test_handoff_requires_separate_admin_origin_for_owner_alert(self):
        self.store.inbound(events(wa())[0])
        env={"RATEC_SUPPORT_OWNER_ALERTS_ENABLED":"1","RATEC_SUPPORT_OWNER_BOT_TOKEN":"123:mock-token",
             "RATEC_SUPPORT_OWNER_CHAT_ID":"999","RATEC_SUPPORT_SITE_URL":"https://rattech.netlify.app",
             "RATEC_SUPPORT_INTAKE_MODE":"whatsapp_handoff"}
        with self.assertRaises(ValueError):
            send_owner_alerts(self.store,env,transport=lambda _:self.fail("No public admin"))
        env["RATEC_SUPPORT_ADMIN_ORIGIN"]="https://private.example"
        calls=[]
        self.assertEqual(send_owner_alerts(self.store,env,transport=calls.append)["sent"],1)
        self.assertIn("https://private.example/admin/",json.loads(calls[0].data)["text"])
    def test_http_end_to_end(self):
        server=SupportServer(("127.0.0.1",0),self.store,CFG)
        worker=threading.Thread(target=server.serve_forever,daemon=True); worker.start()
        url=f"http://127.0.0.1:{server.server_port}"
        def request(path, data=None, headers=None):
            return urlopen(Request(url+path,data=data,headers=headers or {}),timeout=5)
        try:
            with request("/webhook?"+urlencode({"hub.mode":"subscribe","hub.verify_token":CFG["verify_token"],"hub.challenge":"123"})) as r:
                self.assertEqual(r.read(),b"123")
            with self.assertRaises(HTTPError) as e:
                request("/webhook?hub.mode=subscribe&hub.verify_token=wrong")
            self.assertEqual(e.exception.code,403)
            raw=json.dumps(wa()).encode()
            with self.assertRaises(HTTPError) as e:
                request("/webhook",raw,{"X-Hub-Signature-256":"wrong"})
            self.assertEqual(e.exception.code,403)
            sig="sha256="+hmac.new(CFG["app_secret"].encode(),raw,hashlib.sha256).hexdigest()
            with request("/webhook",raw,{"X-Hub-Signature-256":sig}) as r:
                self.assertEqual(r.status,200)
            d=self.store.tickets()[0]
            form=urlencode({"name":"<script>alert(1)</script>","description":"Testei monitor externo","ref":d["ref"],"consent":"yes"}).encode()
            with request("/atendimento",form,{"Content-Type":"application/x-www-form-urlencoded"}) as r:
                self.assertIn(b"Chamado recebido",r.read())
            with self.assertRaises(HTTPError) as e: request("/admin")
            self.assertEqual(e.exception.code,401)
            auth="Basic "+base64.b64encode(("admin:"+CFG["admin_password"]).encode()).decode()
            with request("/admin/"+d["id"],headers={"Authorization":auth}) as r:
                content=r.read()
                self.assertIn(b"&lt;script&gt;",content)
                self.assertNotIn(b"<script>",content)
                self.assertEqual(r.headers["Cache-Control"],"no-store")
            with request("/admin/"+d["id"]+"?format=txt",headers={"Authorization":auth}) as r:
                self.assertIn(b"RATEC |",r.read())
                self.assertIn("attachment",r.headers["Content-Disposition"])
        finally:
            server.shutdown(); server.server_close(); worker.join(5)

if __name__=="__main__": unittest.main()
