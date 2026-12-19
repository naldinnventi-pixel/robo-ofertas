import datetime as dt
import json
import unittest
from cupon import fresh,text_msg,digest_parts,TZ,DATA
class TestCoupon(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime(2026,12,19,1,0,tzinfo=TZ)
        self.data=[{'store': 'Mercado Livre', 'label': 'Meli+ tecnologia', 'code': 'MELIMAISTEMTEC', 'benefit': '10% OFF', 'rules': 'Exclusivo Meli+. A partir de R$ 199, limitado a R$ 100. Divulgado em 18/12; confirme se continua disponível.', 'link': 'https://mercadolivre.com/sec/2eyd4MA', 'affiliate': True, 'source': 'https://www.melhorescartoes.com.br/cupom-mercado-livre-20-off-18dez26.html', 'verified_at': '2026-12-18T12:01:00-03:00'}, {'store': 'Mercado Livre', 'label': 'Cupom 20 por cento', 'code': 'BHDJEBU', 'benefit': '20% OFF', 'rules': 'Acima de R$ 119, limitado a R$ 40. Verifique produtos e contas elegíveis.', 'link': 'https://www.mercadolivre.com.br/cupons', 'source': 'https://cupomspot.com.br/cupons/mercado-livre/hoje', 'verified_at': '2026-12-19T00:07:00-03:00'}, {'store': 'Shopee', 'label': 'Lojas Oficiais (resgate)', 'code': '', 'benefit': '20% OFF', 'rules': 'Lojas oficiais, limitado a R$ 20. Resgate no app; disponibilidade varia. Validade divulgada: 20/12.', 'link': 'https://shopee.com.br/m/cupom-de-desconto', 'source': 'https://cupomspot.com.br/cupons/shopee/hoje', 'verified_at': '2026-12-18T15:14:00-03:00', 'expires_at': '2026-12-21T00:00:00-03:00'}]
    def test_fresh_and_format(self):
        x=fresh(self.data,self.now)
        self.assertEqual(len(x),3)
        self.assertIn('*MELIMAISTEMTEC*',text_msg(x,self.now))
        self.assertIn('<b>BHDJEBU</b>',text_msg(x,self.now,True))
    def test_expired_and_duplicate(self):
        self.assertEqual(len(fresh(self.data+self.data,self.now)),3)
        self.assertFalse(fresh(self.data,self.now+dt.timedelta(days=2)))
    def test_reject_unknown_host(self):
        self.assertFalse(fresh([{**self.data[0],'link':'https://evil.example/coupon'}],self.now))
    def test_digest_keeps_all_current_coupons(self):
        records=[{**self.data[0], 'code':'PROMO'+str(i),'rules':'Condições: '+('a'*300)} for i in range(20)]
        parts=list(digest_parts(fresh(records,self.now),self.now))
        self.assertGreater(len(parts),1)
        self.assertTrue(all(len(p)<=3800 for p in parts))
        self.assertTrue(all('*PROMO'+str(i)+'*' in '\n'.join(parts) for i in range(20)))
    def test_reject_future(self):
        self.assertFalse(fresh([{**self.data[0],'verified_at':'2026-12-20T01:00:00-03:00'}],self.now))
if __name__=='__main__': unittest.main()
