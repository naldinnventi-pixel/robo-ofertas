"""Base inicial de triagem RATEC. Hipóteses, não diagnósticos confirmados."""
import unicodedata

VERSION = "2026.12.18.1"


def normal(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.lower())
                   if not unicodedata.combining(c))


CASES = [
    {
        "id": "padaria", "title": "Projeto de sistema para padaria",
        "matches": ("padaria", "panificadora"),
        "questions": ["Quantos caixas, funcionários e lojas? Há balança ou impressora?",
                      "Precisa de estoque, produção, encomendas, delivery e controle de perdas?",
                      "Quais meios de pagamento, orçamento e prazo? Há sistema ou dados existentes?",
                      "Precisa de emissão fiscal? Confirme exigências com contador e fornecedor fiscal."],
        "actions": ["Mapear o fluxo de venda, caixa e fechamento com o cliente.",
                    "Propor MVP: produtos, vendas, pagamentos, estoque e relatório diário.",
                    "Definir perfis, auditoria, backups e operação em caso de internet instável.",
                    "Validar hardware e integração fiscal antes de prometer prazos ou valores.",
                    "Entregar protótipo, obter aceite e só então estimar escopo e implantação."],
        "safety": "Não pedir credenciais, dados reais de clientes ou documentos fiscais durante a triagem."
    },
    {
        "id": "sem_video", "title": "Computador liga, mas não apresenta imagem",
        "matches": ("sem video", "nao da video", "nao da imagem", "sem imagem",
                    "tela preta", "nao aparece imagem", "liga mas nao", "liga porem nao"),
        "questions": ["É notebook ou desktop? Qual modelo? O problema ocorre antes ou depois do logotipo?",
                      "LEDs, ventoinha ou sons de inicialização aparecem? Há sinais de POST?",
                      "Houve queda, líquido, atualização ou troca de peça? Usou monitor externo?"],
        "actions": ["Tela/entrada/cabo: testar brilho, seleção da entrada e cabo/monitor externo conhecido, quando aplicável.",
                    "Display/backlight: no notebook, verificar se existe imagem muito fraca com iluminação externa; não abrir a tela.",
                    "POST/RAM: registrar LEDs/bipes conforme manual. Só técnico deve manipular módulos com equipamento desligado e energia desconectada.",
                    "GPU/placa-mãe/alimentação: se não houver imagem em nenhuma saída, encaminhar para diagnóstico de bancada; não abrir fonte.",
                    "Windows/driver: se logotipo ou BIOS aparecem mas o sistema fica preto, testar recuperação e modo seguro sem apagar dados."],
        "safety": "Se houver cheiro de queimado, líquido, superaquecimento ou bateria estufada, desligar, desconectar se for seguro e encaminhar. Não formatar sem backup e autorização."
    },
    {
        "id": "boot", "title": "Windows não inicializa ou apresenta erro",
        "matches": ("windows nao inicia", "windows nao liga", "tela azul", "reparo automatico",
                    "nao inicializa", "loop de inicializacao", "erro de boot"),
        "questions": ["Qual mensagem/código exato? O equipamento chega ao logotipo?",
                      "Houve atualização, queda de energia ou ruído do disco? Existe backup?"],
        "actions": ["Fotografar/registrar o código e testar periféricos desconectados.",
                    "Confirmar integridade do armazenamento e disponibilidade de backup.",
                    "Avaliar ambiente de recuperação, modo seguro e restauração conforme erro.",
                    "Reinstalação apenas após autorização e proteção dos dados."],
        "safety": "Não executar comandos destrutivos nem formatar antes de preservar os dados."
    },
    {
        "id": "energia", "title": "Equipamento sem energia ou sem carga",
        "matches": ("nao liga", "nao carrega", "sem energia", "bateria descarrega"),
        "questions": ["Qual modelo e carregador? O LED de carga acende? Houve queda, líquido ou dano?",
                      "Funciona com outra tomada ou carregador compatível verificado?"],
        "actions": ["Inspecionar externa e visualmente tomada, cabo, conector e carregador.",
                    "Testar fonte/carregador compatível e em condições conhecidas, sem improvisar.",
                    "Se persistir, avaliar bateria, conector, circuito de carga e placa em bancada."],
        "safety": "Não usar carregador incompatível, abrir fonte ou manipular bateria estufada."
    },
    {
        "id": "rede", "title": "Rede ou conexão instável",
        "matches": ("internet", "wifi", "wi-fi", "ping", "rede", "conexao"),
        "questions": ["Acontece em um ou todos os dispositivos? Cabo ou Wi-Fi?",
                      "Qual erro, frequência e horário? O roteador e outros serviços funcionam?"],
        "actions": ["Separar falha local, roteador e operadora comparando dispositivos e conexões.",
                    "Registrar intensidade de sinal, perda de pacotes e latência sem alterar configurações sensíveis.",
                    "Testar outro cabo/porta quando aplicável; escalar para operadora se evidências indicarem falha externa."],
        "safety": "Não resetar roteador ou alterar firewall sem registrar configuração e autorização."
    },
    {
        "id": "desempenho", "title": "Computador lento ou travando",
        "matches": ("lento", "lentidao", "travando", "congelando", "muito lento"),
        "questions": ["Qual sistema, RAM, armazenamento e quando começou?", "Acontece em algum programa específico? Há backup?"],
        "actions": ["Medir CPU, RAM, espaço e atividade do disco no Gerenciador de Tarefas.",
                    "Investigar aplicativos em segundo plano, atualizações e saúde do armazenamento.",
                    "Verificar temperatura e segurança com ferramentas confiáveis; propor upgrade só após evidência."],
        "safety": "Evitar ferramentas de limpeza desconhecidas e remoção de arquivos pessoais."
    },
    {
        "id": "software", "title": "Solicitação de desenvolvimento de software",
        "matches": ("sistema", "aplicativo", "desenvolver", "criar site", "software", "plataforma"),
        "questions": ["Qual negócio, objetivo, usuários e problema a resolver?",
                      "Quais funções indispensáveis, dispositivos, integrações, orçamento e prazo?",
                      "Há sistema atual, dados a migrar e necessidades de privacidade?"],
        "actions": ["Documentar problema, fluxo atual, requisitos e critérios de aceite.",
                    "Priorizar MVP, desenhar telas e arquitetura de acordo com o contexto.",
                    "Estimar esforço e custo após descoberta; incluir testes, backup e implantação."],
        "safety": "Não prometer prazo, preço, integração ou conformidade antes da validação."
    }
]
FALLBACK = {
    "id": "geral", "title": "Triagem inicial — informações insuficientes",
    "questions": ["Qual o objetivo ou sintoma exato? Quando começou?",
                  "Qual dispositivo, versão, modelo ou contexto? O que já tentou?",
                  "Qual resultado esperado, urgência e disponibilidade para atendimento?"],
    "actions": ["Registrar evidências, reproduzir com segurança e levantar requisitos.",
                "Separar observações de hipóteses; pesquisar documentação oficial específica.",
                "Solicitar revisão humana e propor próximos passos conforme as respostas."],
    "safety": "Não solicitar senhas, códigos de acesso, CPF ou dados desnecessários. Não alterar ou apagar dados sem consentimento."
}


def triage(description):
    value = normal(description)
    # 'liga mas nao' é amplo; só tratar vídeo se houver referência a display.
    matches = []
    for case in CASES:
        hits = sum(phrase in value for phrase in case["matches"])
        if case["id"] == "sem_video" and not any(x in value for x in
                ("video", "imagem", "tela", "monitor", "display")):
            hits = 0
        if hits:
            matches.append((case, hits))
    # Priorizar a ordem de categorias específicas; software genérico fica por último.
    primary = matches[0][0] if matches else FALLBACK
    return {"version": VERSION, "case": primary["id"], "category": primary["title"],
            "questions": primary["questions"], "actions": primary["actions"],
            "safety": primary["safety"],
            "other_categories": [case["title"] for case, _ in matches[1:]
                                 if case["id"] != "software"],
            "confidence": "Triagem preliminar, requer confirmação humana.",
            "draft": "Obrigado pelo contato! Para preparar uma solução adequada, precisamos confirmar algumas informações. Nossa equipe revisará seu chamado antes de recomendar qualquer intervenção."}
