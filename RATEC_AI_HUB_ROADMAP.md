# RATEC AI HUB — plano de evolução

Este documento descreve a evolução incremental do Robô de Ofertas. O objetivo é preservar as integrações que já funcionam e adicionar capacidades profissionais sem colocar a operação atual em risco.

## Estado da implementação — 18/12/2026

- Base documental e de segurança criada em branch isolada.
- Editor audiovisual inicial implementado em ratec_editor.py, com renderização local, quatro cenas e movimento de zoom.
- Análise editorial inicial implementada em ratec_analytics.py, somente leitura e sem serviços externos.
- CI isolado executa testes, verifica sintaxe e gera prévia MP4 para revisão.
- Validação no GitHub Actions: 31 testes aprovados na rodada anterior; os três ritmos também geram MP4s reais no CI e vídeo de teste renderizado em 1080x1920, 30 FPS.
- O editor aceita também os nomes de campos de oferta usados pelo seletor TikTok atual, mas ainda não está integrado aos fluxos de produção: os geradores antigos e os workflows atuais permanecem sem alterações.
- Download de imagens restringe HTTPS público e bloqueia destinos privados/locais; o relatório editorial usa somente curtidas e visualizações efetivamente coletadas.
- Telegram: grupo silencioso, alertas pessoais opt-in por categoria e modelo, preferências cifradas e fila de alertas adiados por rate limit.
- Produção local: voz Windows/Piper opcional, gravação, filmagem de produto, mixagem e verificação de áudio/vídeo. Voz neural e dispositivo real ainda não homologados.
- Fila SQLite e painel local em `ratec_hub.py`: backups testados, deduplicação por conta/rede/hash, horários experimentais ou sugeridos por métricas locais, visibilidade explícita e conectores oficiais com testes simulados. `produce` integra edição local ao agendamento. Testes de publicação não enviam a redes reais.
- CI inclui Windows hospedado, além do Ubuntu. Não representa teste no computador pessoal do responsável.
- Produção em lote: leitura não destrutiva de ofertas.csv, conferência de preço/validade e mídia local, alternância por categoria, três aberturas visuais, horários da fila e proteção por chave original de oferta/preço. O worker bloqueia ofertas fora da validade. Consulte RATEC_LOTE.md.
- Conferência automática: conexão isolada da planilha com as APIs Mercado Livre/Shopee, cadastro de mídia autorizada, download de imagem somente quando coincide com o cadastro e a API, manifesto atômico, integração com o lote e reconsulta obrigatória para tarefas automáticas antes do envio live. Contratos testados com respostas simuladas; credenciais reais não homologadas. Consulte RATEC_VERIFICACAO.md.
- Pendências: homologação OAuth e identidade/renovação de tokens, monitoramento de processamento remoto, TikTok direto aprovado, coleta de métricas multicanal, homologação da conferência automática com as credenciais reais e expansão de provedores, atendimento WhatsApp Business, páginas de divulgação e evolução visual do editor.

## Princípios
1. **Não interromper o robô atual:** Mercado Livre, Shopee e Telegram continuam sendo a referência até que cada substituição seja testada.
2. **Evoluir em paralelo:** todo desenvolvimento novo acontece em branch própria e entra em main somente após revisão e testes.
3. **Publicação segura:** nenhuma rede recebe publicação automática até que credenciais, permissões, limites e fluxo de aprovação sejam validados.
4. **Conteúdo original:** analisar padrões de desempenho (gancho, duração, ritmo, estrutura, retenção e CTA), sem copiar vídeos, roteiros, imagens ou áudio de terceiros.
5. **Falhas recuperáveis:** tarefas com logs, tentativas controladas, idempotência e fila de erros; uma falha numa rede não deve interromper as demais.
6. **Segredos fora do Git:** credenciais em secrets protegidos, nunca em código, CSV, artefatos ou logs.

## O que já existe
- Coleta e publicação de ofertas do Mercado Livre e Shopee.
- Bot do Telegram, tópicos, fila de ofertas e estado persistido em JSON/CSV.
- Geração de vídeo vertical em Python/Pillow/FFmpeg.
- Integração TikTok Content Posting API com modo rascunho/direto e leitura de métricas.
- Publicação de Reels via integração Meta em publicar.py.
- whatsapp.py prepara pacotes de ofertas e envia ao Telegram para publicação manual; ainda não é um atendente conversacional WhatsApp Business.

## Arquitetura-alvo incremental
### Dados e integrações
- Preservar inicialmente os adaptadores existentes de Mercado Livre, Shopee e Telegram.
- Definir contratos comuns para oferta, produto, vídeo, publicação e métricas.
- Migrar gradualmente o estado operacional de JSON/CSV para PostgreSQL/Supabase, com backup e migração reversível.
- Guardar mídia em armazenamento de objetos (S3/R2), não em commits Git.

### Inteligência editorial
- Pontuar ofertas por desconto real, preço, comissão, qualidade da imagem, categoria, disponibilidade e repetição.
- Criar biblioteca de formatos e roteiros configuráveis por marca/canal.
- Gerar variações de gancho, roteiro, CTA, duração e enquadramento.
- Analisar métricas por publicação e aprender com amostras suficientes.

### Produção audiovisual
- Manter FFmpeg como motor de renderização.
- Evoluir de slides estáticos para cenas compostas, motion graphics, animação, legendas temporizadas, narração opcional e mixagem.
- Usar templates versionados e parâmetros de marca.
- Validar automaticamente proporção, duração, resolução, codec, volume e áreas seguras.
- Permitir trilha nativa adicionada na plataforma; não incorporar música protegida sem licença.

### Distribuição e analytics
- Adaptadores independentes para Instagram, TikTok, YouTube e Telegram.
- OAuth/token refresh, verificação de status, limites e registro de IDs de publicação.
- Quando a API exigir aprovação ou não permitir publicação pública automática, criar rascunho e solicitar aprovação humana.
- Consolidar visualizações, retenção quando disponível, curtidas, comentários, compartilhamentos e cliques.

### Atendimento WhatsApp
- Integração planejada pela WhatsApp Business Platform/Cloud API oficial, com webhook, catálogo verificado, janela de atendimento e templates aprovados quando aplicável.
- Respostas consultam dados atuais; nunca inventar preço, estoque, cupom ou validade.
- Escalonamento para atendimento humano.

### Operação
- Painel web para fila, calendário, prévias, aprovações, métricas, contas conectadas e logs.
- Worker/fila para renderização e publicação; agendador separado da interface.
- Ambientes de desenvolvimento, homologação e produção.

## Etapas
### Fase 0 — proteção e diagnóstico
- Branch isolada, inventário de integrações, revisão de dados públicos, dependências e fluxos.
- Definir testes de regressão para os fluxos atuais.
### Fase 1 — base confiável
- Configuração tipada, validação de ambiente, logging estruturado, erros uniformes e testes.
- Persistência com migrações e backups.
### Fase 2 — editor audiovisual
- Motor de cenas e templates variados, legendas temporizadas, voz opcional, efeitos e renderização em fila.
- Prévia e aprovação antes de habilitar postagem automática.
### Fase 3 — inteligência de conteúdo
- Coleta de métricas permitidas, experimentos controlados e seleção adaptativa de formatos/horários.
### Fase 4 — distribuição multicanal
- Homologar cada conta individualmente, começar em rascunho/teste e habilitar automação conforme permissões.
### Fase 5 — WhatsApp e painel
- Webhook oficial, respostas com catálogo verificado e transferência para humano; painel operacional.


## Política financeira inicial — orçamento zero
O orçamento inicial autorizado para serviços externos de IA é **R$ 0,00 por mês**. A referência anterior de “até R$ 50” foi substituída por esta política.

### Regras obrigatórias
- Não contratar, ativar ou consumir APIs pagas de IA no MVP.
- Não cadastrar cartão, habilitar cobrança automática ou iniciar teste que possa virar assinatura sem autorização explícita.
- Serviços com camada gratuita só podem ser usados se não exigirem compromisso financeiro; respeitar cotas e limites gratuitos.
- Implementar controle de custos com padrão `0`: chamadas pagas bloqueadas por configuração, sem fallback silencioso para serviço pago.
- Se uma funcionalidade depender de serviço pago, ela deve ficar desativada e explicar o motivo; nunca gerar cobrança para concluir uma tarefa.
- Qualquer futura mudança de orçamento exige aprovação explícita do responsável antes de habilitar o serviço.

### Estratégia do MVP sem custos de IA
- Aproveitar o Python, Pillow e FFmpeg já presentes no projeto para edição, composição, legendas, animações, efeitos e renderização local. FFmpeg oferece filtros e processamento de áudio/vídeo documentados oficialmente: https://ffmpeg.org/ffmpeg.html
- Começar a inteligência editorial com regras, templates, pontuação heurística, testes A/B simples e métricas das próprias publicações, sem depender de chamadas a LLM.
- Usar recursos locais/gratuitos apenas após validar requisitos de hardware, licença, privacidade e custo operacional.
- Priorizar ferramentas oficiais e limites gratuitos das plataformas; separar custos de IA de eventuais custos de infraestrutura ou serviços de publicação.
- Medir resultados e reinvestir somente depois que houver receita, com orçamento aprovado e teto mensal configurável.

### Critério para liberar IA paga no futuro
1. Demonstrar qual resultado concreto o serviço pago melhora.
2. Estimar custo por vídeo, publicação e mês antes da ativação.
3. Definir teto mensal e bloqueio automático ao atingir o limite.
4. Obter aprovação explícita antes de inserir credenciais ou habilitar cobranças.


## Critérios mínimos para produção
- Testes de regressão aprovados para ofertas e Telegram.
- Nenhuma credencial em arquivos versionados ou logs.
- Backup e restauração testados.
- Publicação duplicada impedida por chave idempotente.
- Falhas e tentativas visíveis.
- Aprovação humana disponível para novos formatos e contas.
- Cada plataforma homologada separadamente.
