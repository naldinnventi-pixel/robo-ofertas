"""Alertas opt-in no privado. Preferências ficam na seção cifrada de estado.json."""
import re
import time
import unicodedata
import urllib.error

import bot

TUDO = "*"
MAX_TERMOS = 15
MAX_TERMO = 64
MAX_PENDENTES = 5000
PRAZO_ALERTA = 48 * 3600
MAX_POR_RODADA = 250
COMANDOS = {"/start", "/alertas", "/meusalertas", "/seguir", "/produto",
            "/remover", "/parar", "/stop", "/som", "/silenciar"}


def _subs(estado):
    return estado.setdefault("assinantes", {})


def normalizar(texto):
    """Palavras inteiras, sem acentos; RTX-4060 e RTX 4060 são equivalentes."""
    texto = unicodedata.normalize("NFKD", str(texto or "").casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", texto))


def _perfil(valor):
    # Compatível com assinantes antigos, armazenados como lista de categorias.
    if isinstance(valor, list):
        valor = {"categorias": valor}
    if not isinstance(valor, dict):
        valor = {}
    cats = valor.get("categorias", [])
    termos = valor.get("termos", [])
    return {
        "categorias": sorted({x for x in cats if isinstance(x, str)}) if isinstance(cats, list) else [],
        "termos": sorted({normalizar(x) for x in termos if isinstance(x, str) and normalizar(x)})[:MAX_TERMOS]
        if isinstance(termos, list) else [],
        "silencioso": valor.get("silencioso") is True,
    }


def _ativo(perfil):
    return bool(perfil["categorias"] or perfil["termos"])


def _cancelar(estado, uid):
    _subs(estado).pop(str(uid), None)
    if "alertas_pendentes" in estado:
        estado["alertas_pendentes"] = [p for p in estado["alertas_pendentes"] if p["uid"] != str(uid)]


def _salvar(estado, uid, perfil):
    if _ativo(perfil):
        _subs(estado)[str(uid)] = perfil
    else:
        _cancelar(estado, uid)


def _uid_privado(obj, msg):
    uid = (obj.get("from") or {}).get("id")
    chat = (msg.get("chat") or {})
    return uid if type(uid) is int and uid > 0 and chat.get("type") == "private" and chat.get("id") == uid else None


def comando_alertas(texto):
    return (texto or "").strip().split(maxsplit=1)[0].lower().split("@", 1)[0] in COMANDOS if (texto or "").strip() else False


def teclado(perfil, topicos):
    perfil = _perfil(perfil)
    escolhidas = perfil["categorias"]
    botoes = []
    for cat, nome in topicos.items():
        marcado = cat in escolhidas or TUDO in escolhidas
        botoes.append({"text": ("✅ " if marcado else "▫️ ") + nome[:28], "callback_data": f"sub:{cat}"})
    linhas = [botoes[i:i + 2] for i in range(0, len(botoes), 2)]
    linhas.append([{"text": ("✅ " if TUDO in escolhidas else "▫️ ") + "Quero tudo", "callback_data": "sub:*"}])
    linhas.append([{"text": "🔕 Som desligado" if perfil["silencioso"] else "🔔 Som ligado", "callback_data": "sub:sound"},
                   {"text": "Parar e apagar alertas", "callback_data": "sub:stop"}])
    return {"inline_keyboard": linhas}


def _texto_menu(perfil, topicos):
    cats = perfil["categorias"]
    termos = perfil["termos"]
    cat_texto = "Todas" if TUDO in cats else ", ".join(topicos.get(c, c) for c in cats) or "Nenhuma"
    return (
        "🔔 Alertas da Rattech Promos\n\n"
        "As ofertas do grupo são silenciosas. Escolha o que quer receber aqui no privado: "
        "categorias inteiras ou modelos específicos.\n\n"
        f"Categorias: {cat_texto}\n"
        f"Produtos/modelos: {', '.join(termos) or 'Nenhum'}\n"
        f"Som no privado: {'desligado' if perfil['silencioso'] else 'ligado'}\n\n"
        "Para seguir somente um modelo, desmarque as categorias e envie /seguir RTX 4060. "
        "Outros exemplos: /seguir Ryzen 5 5600, /seguir air fryer. "
        "Você recebe se a categoria OU o termo combinar; só um aviso por publicação.\n"
        "Use /remover RTX 4060 para excluir um modelo, /meusalertas para consultar, "
        "/silenciar ou /som para ajustar o som, e /parar para cancelar e apagar suas preferências.\n\n"
        "O bot verifica mensagens periodicamente; o menu pode demorar alguns minutos para atualizar."
    )


def _boas_vindas(uid, estado, topicos, aviso=""):
    perfil = _perfil(_subs(estado).get(str(uid)))
    texto = _texto_menu(perfil, topicos)
    bot.tg("sendMessage", {"chat_id": uid, "reply_markup": teclado(perfil, topicos),
                           "text": (aviso + "\n\n" if aviso else "") + texto})


def mensagem(msg, estado, topicos):
    uid = _uid_privado(msg, msg)
    if not uid:
        return
    texto = (msg.get("text") or "").strip()
    partes = texto.split(maxsplit=1)
    cmd = partes[0].lower().split("@", 1)[0] if partes else ""
    arg = partes[1] if len(partes) > 1 else ""
    perfil = _perfil(_subs(estado).get(str(uid)))
    aviso = ""
    if cmd in ("/parar", "/stop", "parar", "sair"):
        _cancelar(estado, uid)
        bot.tg("sendMessage", {"chat_id": uid, "text": "🔕 Alertas cancelados e preferências apagadas. Para voltar, mande /start."})
        return
    if cmd in ("/seguir", "/produto", "/remover"):
        termo = normalizar(arg)
        if not 2 <= len(termo) <= MAX_TERMO or len(arg) > 128:
            aviso = "Informe um produto ou modelo, por exemplo /seguir RTX 4060 (até 64 caracteres)."
        elif cmd == "/remover":
            perfil["termos"] = [t for t in perfil["termos"] if t != termo]
            aviso = "Modelo removido."
        elif termo in perfil["termos"]:
            aviso = "Você já segue esse modelo."
        elif len(perfil["termos"]) >= MAX_TERMOS:
            aviso = f"Limite de {MAX_TERMOS} modelos. Remova um antes de adicionar outro."
        else:
            if TUDO in perfil["categorias"]:
                perfil["categorias"] = []
                aviso = "Modo Quero tudo desativado para seguir apenas seus interesses. "
            perfil["termos"] = sorted(perfil["termos"] + [termo])
            aviso += f"Você está seguindo {termo}."
        _salvar(estado, uid, perfil)
    elif cmd in ("/silenciar", "/som"):
        if _ativo(perfil):
            perfil["silencioso"] = cmd == "/silenciar"
            _salvar(estado, uid, perfil)
            aviso = "Som dos alertas atualizado."
        else:
            aviso = "Escolha um interesse primeiro."
    _boas_vindas(uid, estado, topicos, aviso)


def callback(cb, estado, topicos):
    m = cb.get("message") or {}
    uid = _uid_privado(cb, m)
    dado = cb.get("data") or ""
    if not uid or not dado.startswith("sub:"):
        return
    cat = dado[4:]
    perfil = _perfil(_subs(estado).get(str(uid)))
    cats = set(perfil["categorias"])
    aviso = "Atualizado"
    if cat == "stop":
        perfil = _perfil(None)
        cats = set()
        aviso = "Alertas cancelados e preferências apagadas"
    elif cat == "sound":
        if _ativo(perfil):
            perfil["silencioso"] = not perfil["silencioso"]
        else:
            aviso = "Escolha um interesse primeiro"
    elif cat == TUDO:
        cats = set() if TUDO in cats else {TUDO}
        aviso = "Você receberá todas as categorias" if cats else "Modo Quero tudo desativado"
    elif cat in topicos:
        if TUDO in cats:
            cats = set(topicos) - {cat}
        elif cat in cats:
            cats.discard(cat)
        else:
            cats.add(cat)
    else:
        return
    perfil["categorias"] = sorted(cats)
    _salvar(estado, uid, perfil)
    try:
        bot.tg("answerCallbackQuery", {"callback_query_id": cb["id"], "text": aviso})
    except Exception:
        pass  # callback pode ter expirado: ainda é possível consultar o menu atualizado
    try:
        bot.tg("editMessageText", {"chat_id": uid, "message_id": m.get("message_id"),
                                    "text": _texto_menu(perfil, topicos),
                                    "reply_markup": teclado(perfil, topicos)})
    except Exception:
        pass


def combina(o, cat, valor):
    perfil = _perfil(valor)
    if TUDO in perfil["categorias"] or cat in perfil["categorias"]:
        return True
    titulo = " " + normalizar(o.get("titulo") or o.get("title")) + " "
    return any(f" {termo} " in titulo for termo in perfil["termos"])


def _copiar(uid, perfil, origem):
    bot.tg("copyMessage", {"chat_id": int(uid), "from_chat_id": origem[0],
                            "message_id": origem[1],
                            "disable_notification": "true" if perfil["silencioso"] else "false"})


def _enfileirar(estado, restantes, o, cat, origem):
    if not origem or not origem[1]:
        return
    fila = estado.setdefault("alertas_pendentes", [])
    chaves = {(p["uid"], p["grupo"], p["mensagem"]) for p in fila}
    for uid in restantes:
        chave = (uid, origem[0], origem[1])
        if chave not in chaves:
            fila.append({"uid": uid, "grupo": origem[0], "mensagem": origem[1],
                         "titulo": str(o.get("titulo") or "")[:500], "categoria": cat,
                         "vence": time.time() + PRAZO_ALERTA})
            chaves.add(chave)
    if len(fila) > MAX_PENDENTES:
        print("Fila de alertas atingiu o limite; ofertas mais antigas serão descartadas.")
        del fila[:-MAX_PENDENTES]


def processar_pendentes(estado):
    """Retoma alertas adiados pelo limite do Telegram, respeitando cancelamentos."""
    fila = estado.get("alertas_pendentes", [])
    if not fila:
        return 0
    restantes = []
    enviados = 0
    tentativas = 0
    for i, p in enumerate(fila):
        uid = p["uid"]
        valor = _subs(estado).get(uid)
        if not valor or p["vence"] < time.time() or not combina({"titulo": p["titulo"]}, p["categoria"], valor):
            continue
        if tentativas >= MAX_POR_RODADA:
            restantes.extend(fila[i:])
            break
        tentativas += 1
        try:
            _copiar(uid, _perfil(valor), (p["grupo"], p["mensagem"]))
            enviados += 1
        except urllib.error.HTTPError as e:
            if e.code == 429:
                restantes.extend(fila[i:])
                break
            if e.code == 403:
                _subs(estado).pop(uid, None)
            else:
                print("Alerta pendente falhou: HTTP", e.code)
        except Exception:
            print("Alerta pendente falhou.")
        time.sleep(0.05)
    estado["alertas_pendentes"] = [p for p in restantes if p["uid"] in _subs(estado)]
    return enviados


def avisar(o, cat, estado, origem=None):
    """Copia o post uma vez para cada pessoa que optou por um interesse correspondente."""
    enviados = 0
    interessados = [uid for uid, valor in list(_subs(estado).items())
                     if str(uid).isdigit() and int(uid) > 0 and combina(o, cat, valor)]
    if estado.get("alertas_pendentes") and origem and origem[1]:
        _enfileirar(estado, interessados, o, cat, origem)
        return 0
    for i, uid in enumerate(interessados):
        if i >= MAX_POR_RODADA and origem and origem[1]:
            _enfileirar(estado, interessados[i:], o, cat, origem)
            break
        perfil = _perfil(_subs(estado).get(uid))
        try:
            if origem and origem[1]:
                _copiar(uid, perfil, origem)
            else:
                bot.enviar(o, int(uid), None, silencioso=perfil["silencioso"])
            enviados += 1
        except urllib.error.HTTPError as e:
            if e.code == 403:
                _cancelar(estado, uid)
            elif e.code == 429:
                _enfileirar(estado, interessados[i:], o, cat, origem)
                print("Limite temporário do Telegram; alertas adiados para a próxima rodada.")
                break
            else:
                print("Alerta no privado falhou: HTTP", e.code)
        except Exception:
            # Não imprimir mensagens que possam conter tokens, links privados ou IDs.
            print("Alerta no privado falhou.")
        time.sleep(0.05)
    return enviados
