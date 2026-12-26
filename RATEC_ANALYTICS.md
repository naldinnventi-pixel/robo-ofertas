# RATEC AI HUB — análise editorial gratuita

O módulo ratec_analytics.py lê as métricas já registradas em estado.json e gera um relatório Markdown local.

## O que analisa
- Visualizações totais e mediana por publicação.
- Categorias e índices de ganchos com quantidade de amostras.
- Taxa observada de curtidas por visualização, pois são as métricas de interação efetivamente armazenadas pelo fluxo atual.
- Sugestões cautelosas apenas quando existe amostra mínima configurável.

## Segurança
- Somente leitura: não grava em estado.json nem altera a fila.
- Não faz chamadas de rede e não usa API de IA.
- Não imprime tokens, identificadores de conta ou dados de mensagens.
- Não muda automaticamente a seleção de produtos, os horários ou os ganchos.

## Uso

    python ratec_analytics.py --input estado.json

Salvar o relatório:

    python ratec_analytics.py --input estado.json --output relatorios/analise_editorial.md

Exigir pelo menos cinco publicações por grupo:

    python ratec_analytics.py --input estado.json --min-samples 5

O relatório é descritivo. Visualizações e curtidas não são vendas, cliques ou comissões. Comentários e compartilhamentos não entram no cálculo porque o fluxo atual não os armazena. Não trate amostras pequenas como prova de que um formato é melhor.
