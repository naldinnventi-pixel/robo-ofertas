"""Diagnóstico da API da Shopee: testa formatos de consulta (não posta nada)."""
import json, bot, shopee_api as s
bot.carregar_env()
testes = {
 "minimo": '{productOfferV2(keyword:"mouse", limit:2){nodes{itemId productName}}}',
 "com_page": '{productOfferV2(keyword:"mouse", page:1, limit:2){nodes{itemId productName priceMin}}}',
 "sort2": '{productOfferV2(keyword:"mouse", sortType:2, page:1, limit:2){nodes{itemId productName priceMin}}}',
 "campos": '{productOfferV2(keyword:"mouse", limit:2){nodes{itemId productName priceMin priceMax priceDiscountRate imageUrl offerLink productLink sales commissionRate ratingStar shopName}}}',
 "query_nome": 'query{productOfferV2(keyword:"mouse", limit:2){nodes{itemId productName}}}',
 "sem_keyword": '{productOfferV2(limit:2){nodes{itemId productName priceMin}}}',
 "shopee_offer": '{shopeeOfferV2(limit:2){nodes{offerName commissionRate}}}',
}
for nome, q in testes.items():
    try:
        print(nome, "OK", json.dumps(s.consultar(q))[:300])
    except Exception as e:
        print(nome, "ERRO", e)
