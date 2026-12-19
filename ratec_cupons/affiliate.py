"""Use the existing Shopee affiliate account. No credential values or URLs in probe logs."""
import json
from urllib.parse import urlparse
from shopee_api import consultar, configurada

ORIGIN_HOSTS = {"shopee.com.br", "www.shopee.com.br"}
RETURN_HOSTS = {"s.shopee.com.br", "shope.ee", "s.shopee.com", "shopee.com.br", "www.shopee.com.br"}

def safe_url(url, hosts):
    try:
        p = urlparse(url)
        return bool(p.scheme == "https" and p.hostname in hosts and not p.username
                    and not p.password and not p.port and 0 < len(url) < 500
                    and not any(c.isspace() for c in url))
    except (TypeError, ValueError):
        return False

def shopee_short_url(origin, request=consultar):
    """Return the actual URL produced for this account, or None; never guess."""
    if not safe_url(origin, ORIGIN_HOSTS):
        return None
    q = 'mutation { generateShortLink(input: { originUrl: ' + json.dumps(origin) + ', subIds: ["rattech", "cupons"] }) { shortLink } }'
    try:
        link = request(q)["generateShortLink"]["shortLink"]
    except Exception:
        return None
    return link if safe_url(link, RETURN_HOSTS) and link != origin else None

def prepare_coupon(item, generate=shopee_short_url, configured=configurada):
    """Preserve explicitly supplied owner links; transparently distinguish generic URLs."""
    if item.get("affiliate") is True:
        return {**item, "affiliate": True, "affiliate_source": "user_provided"}
    if item["store"] == "Shopee" and configured():
        link = generate(item["link"])
        if link and safe_url(link, RETURN_HOSTS):
            return {**item, "link": link, "affiliate": True, "affiliate_source": "shopee_open_api"}
    return {**item, "affiliate": False, "affiliate_source": "official_generic"}

if __name__ == "__main__":
    if not configurada():
        print("SHOPEE_AFFILIATE_SECRETS_NOT_CONFIGURED")
    elif shopee_short_url("https://shopee.com.br/m/cupom-de-desconto"):
        print("SHOPEE_COUPON_LINK_GENERATED")
    else:
        print("SHOPEE_COUPON_LINK_UNAVAILABLE")
