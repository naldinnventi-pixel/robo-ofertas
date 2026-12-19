"""RATEC: verified coupon digest, explicit Telegram-only sender, at-most-once ledger.
No WhatsApp automation, no secrets in source or output. Standard library only.
"""
import argparse, datetime as dt, hashlib, html, json, os, re, subprocess, sys
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'ratec_cupons'
TZ = ZoneInfo('America/Sao_Paulo')
BRANCH = 'feature/ratec-coupons-only'
HOSTS = {'mercadolivre.com', 'www.mercadolivre.com.br', 'mercadolivre.com.br',
         'shopee.com.br', 'www.shopee.com.br'}

def read_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def fresh(records, now):
    valid, seen = [], set()
    for x in records:
        try:
            assert x['store'] in ('Mercado Livre','Shopee')
            assert all(isinstance(x[k],str) and x[k].strip() for k in ('label','benefit','rules','link','source','verified_at'))
            assert len(x['label']) <= 80 and len(x['rules']) <= 400 and len(x['benefit']) <= 90
            url = urlparse(x['link'])
            assert url.scheme == 'https' and url.hostname in HOSTS and not url.username and not url.password and not url.port
            when = dt.datetime.fromisoformat(x['verified_at'])
            assert when.tzinfo and dt.timedelta(0) <= now-when <= dt.timedelta(hours=24)
            if x.get('expires_at'):
                expiry = dt.datetime.fromisoformat(x['expires_at'])
                assert expiry.tzinfo and expiry > now
            code=x.get('code','')
            assert not code or re.fullmatch(r'[A-Z0-9_-]{2,40}',code)
            key=hashlib.sha256((x['store']+'|'+(code or x['label']).upper()).encode()).hexdigest()[:20]
            if key in seen: continue
            seen.add(key)
            valid.append({**x,'key':key})
        except (AssertionError, KeyError, ValueError, TypeError):
            continue
    return valid

def text_msg(items, now, tg=False):
    def b(s):
        return '<b>'+html.escape(s)+'</b>' if tg else '*'+s+'*'
    def e(s): return html.escape(s) if tg else s
    blocks=[]
    for x in items:
        block=[b('🚨 CUPOM | '+x['store'].upper())]
        if x.get('code'): block.append('🏷 CUPOM: '+b(x['code']))
        else: block.append('🏷 '+b(x['label']))
        block += ['👉 '+b(x['benefit']),e(x['rules']),'🛒 Confira e ative:',e(x['link'])]
        if x.get('affiliate'): block.append('Link de afiliado: pode gerar comissão sem alterar seu preço.')
        blocks.append('\n'.join(block))
    result=b('🔥 RATTECH PROMOS | CUPONS '+now.strftime('%d/%m'))+'\n\n'+'\n\n'.join(blocks)+ '\n\n⚠️ Sujeitos a disponibilidade, conta e produtos elegíveis. Confirme no carrinho antes de pagar.'
    if len(result)>3800: raise ValueError('Lote de texto excede o limite; divida em lotes menores.')
    return result

def digest_parts(items, now):
    """Split a complete daily digest into safe Telegram-sized drafts."""
    part = []
    for item in items:
        try:
            text_msg(part + [item], now)
        except ValueError:
            if not part:
                raise
            yield text_msg(part, now)
            part = []
        part.append(item)
    if part:
        yield text_msg(part, now)

def telegram(method, payload, token):
    req=Request('https://api.telegram.org/bot'+token+'/'+method, data=json.dumps(payload).encode(),
        headers={'Content-Type':'application/json'}, method='POST')
    try:
        with urlopen(req,timeout=25) as res: obj=json.load(res)
    except Exception:
        raise RuntimeError('Falha de comunicação com Telegram; não repetir automaticamente.') from None
    if not obj.get('ok'):
        raise RuntimeError('Telegram rejeitou a chamada.') from None
    return obj['result']

def push_ledger(ledger):
    p=DATA/'ledger.json'
    p.write_text(json.dumps(ledger,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    for args in [['git','add','ratec_cupons/ledger.json'],['git','-c','user.name=ratec-coupons','-c','user.email=ratec-coupons@users.noreply.github.com','commit','-m','Atualiza controle de publicação de cupons'],['git','push','origin','HEAD:refs/heads/'+BRANCH]]:
        subprocess.run(args,cwd=ROOT,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def run(send=False):
    now=dt.datetime.now(TZ)
    manifest=read_json(DATA/'inbox.json',{})
    items=fresh(manifest.get('coupons',[]),now)
    ledger=read_json(DATA/'ledger.json',{'entries':{},'batches':0})
    new=[x for x in items if x['key'] not in ledger['entries']]
    if items:
        for preview in digest_parts(items,now):
            print(preview)
    if not new:
        print('Nenhum cupom novo e recente; nenhum envio.')
        return
    if not send:
        print('SIMULAÇÃO: '+str(len(new))+' cupons novos; nenhum envio.')
        return
    if os.environ.get('GITHUB_REF')!='refs/heads/'+BRANCH:
        raise RuntimeError('Envio só permitido no branch de cupons.')
    token=os.environ.get('TELEGRAM_TOKEN','')
    if not token: raise RuntimeError('Credencial do bot indisponível.')
    state=read_json(ROOT/'estado.json',{})
    cfg=os.environ.get('TELEGRAM_GRUPO','')
    group=int(cfg or state.get('grupo') or 0)
    if group>=0: raise RuntimeError('Grupo não configurado.')
    if cfg and state.get('grupo') and int(state['grupo'])!=group:
        raise RuntimeError('Grupo diverge do estado existente; revisão necessária.')
    chat=telegram('getChat',{'chat_id':group},token)
    title=str(chat.get('title','')).casefold()
    if chat.get('type') not in ('group','supergroup') or 'rattech' not in title and 'ratec' not in title:
        raise RuntimeError('Destino não identificado como grupo RATEC/RATTECH.')
    # Reserve before communicating. Unknown outcomes are never auto-retried.
    message=text_msg(new,now,tg=True)
    stamp=now.isoformat()
    ledger['batches']+=1
    for x in new: ledger['entries'][x['key']]={'status':'reserved','date':stamp}
    push_ledger(ledger)
    payload={'chat_id':group,'text':message,'parse_mode':'HTML','link_preview_options':{'is_disabled':True}}
    thread=state.get('topicos',{}).get('geral')
    if isinstance(thread,int) and thread>0: payload['message_thread_id']=thread
    telegram('sendMessage',payload,token)
    for x in new: ledger['entries'][x['key']]['status']='sent'
    push_ledger(ledger)
    print('TELEGRAM_GROUP_SENT: '+str(len(new))+' cupons; lote '+str(ledger['batches']))
    # Every second unique batch: draft only, no WhatsApp send or API workaround.
    if ledger['batches']%2==0:
        owner=int(os.environ.get('TELEGRAM_DONO') or state.get('dono') or 0)
        if owner>0:
            todays=[x for x in items if ledger['entries'].get(x['key'],{}).get('status')=='sent' and dt.datetime.fromisoformat(ledger['entries'][x['key']]['date']).astimezone(TZ).date()==now.date()]
            for digest in digest_parts(todays,now):
                telegram('sendMessage',{'chat_id':owner,'text':'📋 COPIE NO WHATSAPP (rascunho, não publicado)\n\n'+digest,'link_preview_options':{'is_disabled':True}},token)
            print('WHATSAPP_DRAFT_DELIVERED_TO_OWNER_TELEGRAM')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--send',action='store_true')
    args=p.parse_args()
    try: run(args.send)
    except (RuntimeError,ValueError,subprocess.CalledProcessError):
        print('Operação interrompida com segurança; confira o ledger e o destino. Não repetir tentativa incerta.',file=sys.stderr)
        sys.exit(2)
