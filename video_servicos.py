"""Vídeo diário de divulgação dos SERVIÇOS da Rattech (um serviço por dia, em rodízio).

Gancho com a dor do cliente -> o serviço (imagem do catálogo) -> 3 benefícios -> chamada para o WhatsApp.
python video_servicos.py -> midia/servico_hoje.mp4 + midia/servico_hoje_legenda.txt (e manda pro dono)
"""
import json, os
from datetime import datetime
from PIL import Image, ImageDraw

import bot, video
import video_nativo as vn

PASTA = os.path.dirname(os.path.abspath(__file__))
W, H = vn.W, vn.H
ESCURO, AZUL, BRANCO = (11, 18, 32), (34, 211, 238), (255, 255, 255)
WHATS = "(79) 99668-0998"

SERVICOS = [
    {"img": 1, "nome": "Formatação e Windows", "dor": "Seu PC está lento\ne cheio de vírus?",
     "beneficios": ["Backup dos seus arquivos", "Windows, drivers e programas", "PC rápido de novo"],
     "tags": "#formatação #windows #computadorlento"},
    {"img": 2, "nome": "Limpeza e manutenção", "dor": "Seu PC esquenta\ne faz barulho?",
     "beneficios": ["Limpeza interna completa", "Troca de pasta térmica", "Mais desempenho e vida útil"],
     "tags": "#manutencao #limpezadepc #pastatermica"},
    {"img": 3, "nome": "Upgrade de PC e notebook", "dor": "Seu notebook demora\npra ligar?",
     "beneficios": ["SSD: liga em segundos", "Mais memória RAM", "Indicação da peça certa"],
     "tags": "#upgrade #ssd #memoriaram"},
    {"img": 4, "nome": "Diagnóstico e reparo", "dor": "Seu PC não liga\nou dá tela azul?",
     "beneficios": ["Diagnóstico do problema", "Orçamento antes do serviço", "Te explico tudo o que foi feito"],
     "tags": "#assistenciatecnica #reparo #telaazul"},
    {"img": 5, "nome": "Montagem de PC", "dor": "Quer montar um PC\ngamer ou de trabalho?",
     "beneficios": ["Peças certas pro seu orçamento", "Montagem e cabeamento caprichados", "Testado e pronto pra usar"],
     "tags": "#pcgamer #montagemdepc #setupgamer"},
    {"img": 6, "nome": "Sistemas sob medida", "dor": "Ainda controla tudo\nno caderno?",
     "beneficios": ["Vendas, estoque e clientes", "Agenda e relatórios", "Feito pro seu negócio"],
     "tags": "#sistemas #gestao #empreendedorismo"},
    {"img": 7, "nome": "Sites profissionais", "dor": "Sua empresa ainda\nnão tem site?",
     "beneficios": ["Site bonito e rápido", "Botão de WhatsApp e Instagram", "Aparece no Google"],
     "tags": "#site #criacaodesites #negociolocal"},
    {"img": 8, "nome": "Automação e robôs", "dor": "Perde tempo com\ntarefa repetitiva?",
     "beneficios": ["Robôs de atendimento", "Postagens automáticas", "Mais tempo pro que importa"],
     "tags": "#automacao #robo #produtividade"},
]


def tela(fundo=ESCURO):
    img = Image.new("RGB", (W, H), fundo)
    d = ImageDraw.Draw(img)
    d.text((60, 70), "RATTECH", font=video.fonte("black", 54), fill=BRANCO)
    return img, d


def cena_dor(s):
    img, d = tela()
    vn.texto_contorno(d, s["dor"], W // 2, 760, tam=88)
    return img


def cena_servico(s):
    img, d = tela()
    cat = Image.open(os.path.join(PASTA, "midia", "servicos", f"{s['img']}.png")).convert("RGB").resize((1000, 1000))
    img.paste(cat, (40, 420))
    vn.caixa_texto(d, "A Rattech resolve", W // 2, 250, tam=64, fundo=AZUL, cor=ESCURO)
    return img


def cena_beneficios(s, ate):
    img, d = tela()
    vn.caixa_texto(d, s["nome"], W // 2, 420, tam=62, fundo=AZUL, cor=ESCURO)
    f = video.fonte("extra", 58)
    for i, b in enumerate(s["beneficios"][:ate]):
        y = 700 + i * 190
        d.ellipse((90, y, 160, y + 70), fill=AZUL)
        d.line([(108, y + 36), (122, y + 52), (145, y + 20)], fill=ESCURO, width=9)
        d.text((195, y + 2), b, font=f, fill=BRANCO)
    return img


def cena_cta():
    img, d = tela()
    vn.texto_contorno(d, "Chama no\nWhatsApp", W // 2, 560, tam=110)
    y = vn.caixa_texto(d, WHATS, W // 2, 920, tam=78, fundo=(37, 211, 102), cor=BRANCO)
    y = vn.caixa_texto(d, "Orçamento sem compromisso", W // 2, y + 50, tam=54)
    vn.caixa_texto(d, "Itabaiana-SE · @rattech.br", W // 2, y + 60, tam=48, fundo=AZUL, cor=ESCURO)
    return img


def main():
    bot.carregar_env()
    estado = bot.ler_estado()
    i = estado.get("servico_idx", 0) % len(SERVICOS)
    s = SERVICOS[i]
    planos = [(cena_dor(s), 2.2, 1.05), (cena_servico(s), 2.4, 1.06)]
    planos += [(cena_beneficios(s, n), 1.3, 1.02) for n in (1, 2, 3)]
    planos.append((cena_cta(), 3.0, 1.03))
    saida = os.path.join(PASTA, "midia", "servico_hoje.mp4")
    vn.montar(planos, saida, ["lofi", "synthwave", "house", "eletro"])
    lista = "\n".join("✅ " + b for b in s["beneficios"])
    legenda = (f"{s['dor'].replace(chr(10), ' ')} 🤔\n\n"
               f"A Rattech faz {s['nome'].lower()} pra você:\n{lista}\n\n"
               f"📲 Chama no WhatsApp: {WHATS} (wa.me/5579996680998)\n"
               "📍 Itabaiana-SE · orçamento sem compromisso\n\n"
               f"#rattech #itabaiana #sergipe #tecnologia #informatica {s['tags']}")
    open(os.path.join(PASTA, "midia", "servico_hoje_legenda.txt"), "w", encoding="utf-8").write(legenda)
    estado["servico_idx"] = i + 1
    bot.salvar_estado(estado)
    video.guardar_no_repo(["midia/servico_hoje.mp4", "midia/servico_hoje_legenda.txt", "estado.json",
                           "midia/trilhas/ultimas.txt"], "vídeo de serviço da Rattech de hoje")
    print("serviço de hoje:", s["nome"])
    dono = os.environ.get("TELEGRAM_DONO") or estado.get("dono")
    if dono:
        import publicar
        publicar.enviar_video_telegram(saida, "Rattech: serviço do dia\n\n" + legenda, dono)


if __name__ == "__main__":
    main()
