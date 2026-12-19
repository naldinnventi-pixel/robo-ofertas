import unittest
from ratec_cupons.affiliate import prepare_coupon, shopee_short_url

ORIGIN = "https://shopee.com.br/m/cupom-de-desconto"
ITEM = {"store": "Shopee", "link": ORIGIN}
SHORT = "https://s.shopee.com.br/test"

class TestAffiliate(unittest.TestCase):
    def test_request(self):
        def request(q):
            self.assertIn("generateShortLink", q)
            self.assertIn(ORIGIN, q)
            self.assertIn('"rattech"', q)
            return {"generateShortLink": {"shortLink": SHORT}}
        self.assertEqual(shopee_short_url(ORIGIN, request), SHORT)
    def test_reject_untrusted(self):
        self.assertIsNone(shopee_short_url("https://evil.example/cupom", lambda q: self.fail(q)))
        self.assertIsNone(shopee_short_url(ORIGIN, lambda q: {"generateShortLink":{"shortLink":"https://evil.example/abc"}}))
    def test_user_link(self):
        item = {"store":"Mercado Livre","link":"https://mercadolivre.com/sec/EXEMPLO","affiliate":True}
        p = prepare_coupon(item, lambda _: self.fail("no request"))
        self.assertEqual(p["link"], item["link"])
        self.assertEqual(p["affiliate_source"], "user_provided")
    def test_fallback_and_success(self):
        self.assertFalse(prepare_coupon(ITEM, lambda _: None, lambda: True)["affiliate"])
        self.assertFalse(prepare_coupon(ITEM, lambda _: self.fail("not configured"), lambda: False)["affiliate"])
        p = prepare_coupon(ITEM, lambda _: SHORT, lambda: True)
        self.assertEqual(p["link"], SHORT)
        self.assertEqual(p["affiliate_source"], "shopee_open_api")

if __name__ == "__main__": unittest.main()
