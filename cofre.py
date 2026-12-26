"""Guarda os tokens (Mercado Livre, TikTok) CIFRADOS dentro do estado.json.

A chave sai do TELEGRAM_TOKEN (que já é um secret do GitHub), então não precisa de secret novo.
Com isso o repositório pode ficar público (minutos do GitHub Actions ilimitados) sem vazar acesso nenhum.
Se a chave mudar (token do Telegram trocado), os tokens só são gerados de novo; nada quebra.
"""
import base64, copy, hashlib, hmac, json, os

# (seção, campo) que nunca podem ficar em texto aberto
SENSIVEIS = [("ml", "token"), ("ml", "refresh"), ("tiktok", "access"), ("tiktok", "refresh"), ("tiktok", "open_id"),
             ("assinantes", None), ("alertas_pendentes", None), ("dono", None)]  # None = a chave inteira (ids do Telegram de quem assina os alertas)


def _chave():
    t = (os.environ.get("TELEGRAM_TOKEN") or "").strip()
    return hashlib.sha256(("cofre-rattech|" + t).encode()).digest() if t else None


def _fluxo(k, nonce, n):
    saida, i = bytearray(), 0
    while len(saida) < n:
        saida += hashlib.sha256(k + nonce + i.to_bytes(8, "big")).digest()
        i += 1
    return bytes(saida[:n])


def cifrar(dados, k):
    bruto = json.dumps(dados, ensure_ascii=False).encode()
    nonce = os.urandom(16)
    ct = bytes(a ^ b for a, b in zip(bruto, _fluxo(k, nonce, len(bruto))))
    tag = hmac.new(k, nonce + ct, hashlib.sha256).digest()[:16]
    return base64.b64encode(nonce + tag + ct).decode()


def decifrar(texto, k):
    b = base64.b64decode(texto)
    nonce, tag, ct = b[:16], b[16:32], b[32:]
    if not hmac.compare_digest(tag, hmac.new(k, nonce + ct, hashlib.sha256).digest()[:16]):
        raise ValueError("chave errada")
    return json.loads(bytes(a ^ b for a, b in zip(ct, _fluxo(k, nonce, len(ct)))).decode())


def abrir(estado):
    """estado lido do arquivo -> estado com os tokens de volta no lugar."""
    blob = estado.pop("cofre", None)
    k = _chave()
    if blob and k:
        try:
            for chave, v in decifrar(blob, k).items():
                if "." not in chave:
                    estado.setdefault(chave, v)
                    continue
                sec, campo = chave.split(".", 1)
                estado.setdefault(sec, {}).setdefault(campo, v)
        except Exception as e:
            print("[cofre] não consegui abrir os tokens guardados (serão gerados de novo):", e)
    elif blob:
        estado["_cofre_fechado"] = blob  # sem chave (teste local): preserva o que já estava guardado
    return estado


def fechar(estado):
    """estado em memória -> cópia pronta pra salvar, com os tokens cifrados em 'cofre'."""
    e = copy.deepcopy(estado)
    segredos = {}
    for sec, campo in SENSIVEIS:
        if campo is None:
            if sec in e:
                segredos[sec] = e.pop(sec)
            continue
        if isinstance(e.get(sec), dict) and e[sec].get(campo) is not None:
            segredos[f"{sec}.{campo}"] = e[sec].pop(campo)
    k = _chave()
    antigo = e.pop("_cofre_fechado", None)
    if segredos and k:
        e["cofre"] = cifrar(segredos, k)
    elif antigo:
        e["cofre"] = antigo
    return e
