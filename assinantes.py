"""Alertas no privado: quem participa do grupo pode escolher categorias e receber as ofertas no privado do robô.

Fluxo: a pessoa abre o robô e manda /start -> recebe um teclado com os tópicos -> toca para marcar/desmarcar.
Toda oferta postada no grupo também vai, no privado, para quem marcou aquela categoria (ou "Tudo").
/parar cancela. Os ids das pessoas ficam em estado.json (repositório privado).
"""
import bot

TUDO = "*"


def _subs(estado):
    return estado.setdefault("assinantes", {})


def teclado(escolhidas, topicos):
    botoes = []
    for cat, nome in topicos.items():
        marcado = cat in escolhidas or TUDO in escolhidas
        botoes.append({"text": ("✅ " if marcado else "▫️ ") + nome[:28], "callback_data": f"sub:{cat}"})
    linhas = [botoes[i:i + 2] for i in range(0, len(botoes), 2)]
    linhas.append([{"text": ("✅ " if TUDO in escolhidas else "▫️ ") + "Quero tudo", "callback_data": "sub:*"},
                   {"text": "🔕 Parar alertas", "callback_data": "sub:stop"}])
    return {"inline_keyboard": linhas}


def _boas_vindas(uid, estado, topicos):
    escolhidas = _subs(estado).get(str(uid), [])
    bot.tg("sendMessage", {
        "chat_id": uid, "parse_mode": "HTML", "reply_markup": teclado(escolhidas, topicos),
        "text": "👋 <b>Alertas da Rattech Promos</b>\n\n"
                "Toque nas categorias que você quer receber aqui no privado. Toda oferta dessas categorias "
                "que sair no grupo chega pra você também.\n\n"
                "Pode marcar quantas quiser. Para cancelar, toque em 🔕 Parar alertas ou mande /parar.\n"
                "<i>O robô confere as mensagens de tempos em tempos, então a resposta pode levar alguns minutos.</i>"})


def mensagem(msg, estado, topicos):
    """Mensagem no privado de alguém que não é o dono."""
    uid = (msg.get("from") or {}).get("id")
    texto = (msg.get("text") or "").strip().lower()
    if not uid:
        return
    if texto in ("/parar", "parar", "/stop", "sair"):
        _subs(estado).pop(str(uid), None)
        bot.tg("sendMessage", {"chat_id": uid, "text": "🔕 Pronto, você não recebe mais alertas. "
                                                         "Para voltar, mande /start."})
        return
    _boas_vindas(uid, estado, topicos)


def callback(cb, estado, topicos):
    uid = (cb.get("from") or {}).get("id")
    dado = cb.get("data") or ""
    if not uid or not dado.startswith("sub:"):
        return
    cat = dado[4:]
    subs = _subs(estado)
    atual = set(subs.get(str(uid), []))
    if cat == "stop":
        atual = set()
        aviso = "Alertas desligados"
    elif cat == TUDO:
        atual = set() if TUDO in atual else {TUDO}
        aviso = "Vou te mandar tudo" if atual else "Ok, escolha as categorias"
    elif cat in topicos:
        if TUDO in atual:
            atual = set(topicos) - {cat}
        elif cat in atual:
            atual.discard(cat)
        else:
            atual.add(cat)
        aviso = "Atualizado"
    else:
        return
    if atual:
        subs[str(uid)] = sorted(atual)
    else:
        subs.pop(str(uid), None)
    try:
        bot.tg("answerCallbackQuery", {"callback_query_id": cb["id"], "text": aviso})
    except Exception:
        pass  # toques antigos (mais de alguns minutos) não aceitam resposta; tudo bem
    m = cb.get("message") or {}
    try:
        bot.tg("editMessageReplyMarkup", {"chat_id": uid, "message_id": m.get("message_id"),
                                          "reply_markup": teclado(subs.get(str(uid), []), topicos)})
    except Exception:
        pass


def avisar(o, cat, estado):
    """Manda a oferta no privado de quem assinou a categoria. Remove quem bloqueou o robô."""
    enviados = 0
    for uid, cats in list(_subs(estado).items()):
        if cat not in cats and TUDO not in cats:
            continue
        try:
            bot.enviar(o, int(uid), None)
            enviados += 1
        except Exception as e:
            if "403" in str(e) or "blocked" in str(e).lower() or "deactivated" in str(e).lower():
                _subs(estado).pop(uid, None)
            else:
                print("Alerta no privado falhou:", e)
    return enviados
