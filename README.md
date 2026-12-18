# Robô de Ofertas → RATEC AI HUB

Projeto Python que reúne automação de ofertas, conteúdo promocional e integrações de publicação. A evolução para RATEC AI HUB está sendo feita em etapas, preservando os fluxos atuais.

## Módulos existentes
- Bot de ofertas para Mercado Livre/Shopee e Telegram.
- Geração de vídeos e artes promocionais.
- Integrações de rascunho/publicação para TikTok e Instagram, conforme configuração das contas.
- Preparação de pacotes de ofertas para WhatsApp.

Consulte [LEIA-ME.md](LEIA-ME.md) para a operação atual.

## Ferramentas novas em desenvolvimento

### Editor audiovisual local
O módulo ratec_editor.py gera vídeos verticais 1080 × 1920, com quatro cenas, tipografia, movimento de zoom, transições suaves, três ritmos de edição (`standard`, `impact`, `calm`) e trilha local opcional.

    python ratec_editor.py --input oferta.json --output saida/oferta_ratec.mp4

Guia: [RATEC_EDITOR.md](RATEC_EDITOR.md).

### Produção audiovisual no próprio computador
Use o worker ratec_local.py para renderizar com imagem local, narração em português (Windows/Piper ou gravação) e trilha opcional. Confira [RATEC_LOCAL.md](RATEC_LOCAL.md). O worker não publica.

### Conferência automática no Mercado Livre e Shopee
O módulo `ratec_verify.py` liga a planilha existente ao manifesto de produção. Usa cadastro de mídias autorizado, consulta preço pela API, pode gerar o MP4 e agendar sem enviar, reconsultando preços de tarefas automáticas antes de publicação real. Veja [RATEC_VERIFICACAO.md](RATEC_VERIFICACAO.md).

### Produção em lote da planilha de ofertas
O módulo `ratec_batch.py` lê a planilha existente, seleciona ofertas com preço, validade e mídia previamente conferidos, varia ganchos e gera vídeos locais para a fila. Por padrão apenas simula o planejamento. Veja [RATEC_LOTE.md](RATEC_LOTE.md).

### Fila e painel de publicação
A fila SQLite e o painel web local permitem renderizar, agendar, simular e acompanhar os vídeos por conta. O envio real exige configuração das APIs e modo live explícito. Confira [RATEC_PUBLICACAO.md](RATEC_PUBLICACAO.md).

### Análise editorial gratuita
O módulo ratec_analytics.py lê as métricas TikTok existentes e gera um relatório Markdown local. É somente leitura e não faz chamadas de rede.

    python ratec_analytics.py --input estado.json --output relatorios/analise_editorial.md

Guia: [RATEC_ANALYTICS.md](RATEC_ANALYTICS.md).

## Dependências dos módulos novos
- Python 3.10 ou superior.
- Pillow 10 a 12.
- FFmpeg instalado no sistema ou imageio-ffmpeg.
- A análise editorial usa somente a biblioteca padrão do Python.

Instalação para testar o editor:

    python -m pip install "Pillow>=10,<13" imageio-ffmpeg

## Testes

    python -m unittest discover -s tests -v

O workflow RATEC Editor - testes isolados executa os testes em Ubuntu e Windows e gera uma prévia MP4 temporária no GitHub Actions.

## Segurança e custos
- Orçamento inicial de APIs externas de IA: R$ 0,00.
- Os módulos novos não usam APIs pagas de IA. A fila de publicação é simulada por padrão; o worker live exige uma lista explícita de contas homologadas.
- Não compartilhe .env, tokens, estado.json ou backups com dados operacionais.
- O repositório atual é público; consulte [SECURITY.md](SECURITY.md) antes de usar dados reais.

## Plano de evolução
Consulte [RATEC_AI_HUB_ROADMAP.md](RATEC_AI_HUB_ROADMAP.md).
