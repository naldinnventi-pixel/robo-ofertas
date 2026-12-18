# RATEC AI HUB — produção, fila e painel local

## O que mudou

A fila SQLite guarda cópias verificadas por SHA-256 dos MP4, um agendamento por
destino/conta e o histórico dos estados. O bot de ofertas e os agendamentos
existentes não foram ligados à nova fila: a integração é isolada, sem migrar
ou ler estado.json. O mesmo vídeo não é enfileirado duas vezes para a mesma conta
na mesma rede. Nenhum serviço de inteligência artificial pago é usado.

Execute os comandos na branch feature/ratec-ai-hub-foundation.
A instalação gratuita do renderizador Windows está em [RATEC_LOCAL.md](RATEC_LOCAL.md).
Os módulos de fila, painel e postagem usam apenas a biblioteca padrão Python.

## Criar e agendar

Para agendar um vídeo existente, sem enviar nada:

    .\.venv-ratec\Scripts\python.exe ratec_hub.py enqueue --video saida\oferta.mp4 --title "Oferta RATEC" --caption "Confira no grupo" --target telegram:RATEC --target instagram:RATEC --at "2026-12-19T19:00:00-03:00" --privacy public --rights-confirmed

Para renderizar com narração/áudio no próprio PC e adicionar à fila no mesmo comando:

    .\.venv-ratec\Scripts\python.exe ratec_hub.py produce --input oferta.json --foto produto.jpg --title "Oferta RATEC" --caption "Confira no grupo" --style impact --target youtube:RATEC --made-for-kids no --auto --rights-confirmed

O exemplo usa a voz portuguesa instalada no Windows. Acrescente --voz gravacao.wav,
--trilha musica.mp3 ou --piper-exe e --piper-modelo para as alternativas do guia local.
A opção --rights-confirmed só deve ser utilizada para mídia própria ou autorizada.
O YouTube exige escolha verdadeira de conteúdo infantil (yes/no). A visibilidade padrão
é privada. Telegram, Instagram e Facebook só são enviados com --privacy public.
Ao combinar redes, verifique que a visibilidade serve para todas elas.

### Horários

--auto distribui por conta, com intervalo de pelo menos duas horas em relação às
tarefas existentes. Sem dados, usa janelas experimentais às 12h, 18h e 20h, hora
de Brasília (não são horários comprovadamente melhores). Com --metrics metricas.json, 
usa até três horas com maior mediana de visualizações, considerando pelo menos três
publicações por hora da mesma rede/conta. Exemplo de registro:

    [{"destination":"youtube:RATEC","published_at":"2026-12-01T19:00:00-03:00","views":1324}]

A coleta de métricas das várias redes ainda não está integrada. Alimente com dados
autorizados das próprias contas e compare publicações de forma consistente.

## Painel e simulação

    .\.venv-ratec\Scripts\python.exe ratec_hub.py dashboard

Abra http://127.0.0.1:8765 no PC. A interface somente leitura mostra contagem por estado,
filtros por rede, conta/título, horário, resultado e ID remoto quando conhecido.
Não exponha o servidor na internet; não há autenticação remota.

    .\.venv-ratec\Scripts\python.exe ratec_hub.py run
    .\.venv-ratec\Scripts\python.exe ratec_hub.py run --watch

Sem --live o worker apenas lista tarefas vencidas, não altera os estados nem faz chamadas
de rede. Use Ctrl+C para parar a execução contínua (consulta a cada minuto).

## Habilitar uma conta, somente após homologação

Configure tokens de OAuth/Bot API no ambiente local de execução, sem versioná-los,
sem registrar no terminal compartilhado e sem usar cookies do navegador. Os nomes das
variáveis usam o alias da conta (RATEC no exemplo). Para qualquer destino, o token
deve ser aquele da conta exata que se quer usar; não há validação independente de
identidade ou renovação de OAuth nesta fase. Os limites e permissões da plataforma
devem ser verificados na homologação.

| Rede | Variáveis para o alias RATEC | Resultado do worker |
|---|---|---|
| Telegram | RATEC_TELEGRAM_RATEC_TOKEN e RATEC_TELEGRAM_RATEC_CHAT_ID | Envia MP4 silencioso |
| TikTok | RATEC_TIKTOK_RATEC_TOKEN | Envia à caixa de entrada como rascunho (video.upload), não publica publicamente |
| Instagram | RATEC_INSTAGRAM_RATEC_TOKEN, RATEC_INSTAGRAM_RATEC_ID, RATEC_META_GRAPH_VERSION | Cria Reels, verifica processamento e publica |
| Facebook | RATEC_FACEBOOK_RATEC_TOKEN, RATEC_FACEBOOK_RATEC_ID, RATEC_META_GRAPH_VERSION | Envia Reel à página; processamento remoto |
| YouTube | RATEC_YOUTUBE_RATEC_TOKEN | Upload com preferência privada/pública definida e declaração infantil; processamento remoto |

A versão Graph precisa ser uma versão suportada pela conta/aplicativo Meta. Configure a
lista explícita RATEC_LIVE_TARGETS (por exemplo: telegram:RATEC,instagram:RATEC). 
Não habilite as rotinas antiga e nova para a mesma publicação sem integração, pois a
deduplicação cobre a fila nova, não o histórico do robô anterior. Os testes usam respostas
simuladas; não garantem que a credencial/permissão real ou o fluxo de API seja aceito.

Quando a homologação estiver concluída, execute:

    .\.venv-ratec\Scripts\python.exe ratec_hub.py run --live --watch

A máquina precisa estar ligada e o worker em execução. Na inicialização do Windows,
é possível criar uma tarefa no Agendador de Tarefas (conta do usuário, iniciar na pasta
do projeto, executar o Python do venv com os argumentos acima, reiniciar em falha,
não iniciar outra instância). As credenciais não devem aparecer nos argumentos da
tarefa. Não foi criada tarefa no PC do usuário.

## Backup, falha e restauração

    .\.venv-ratec\Scripts\python.exe ratec_hub.py backup ratec-backups\2026-12-18
    .\.venv-ratec\Scripts\python.exe ratec_hub.py list
    .\.venv-ratec\Scripts\python.exe ratec_hub.py retry-blocked ID
    .\.venv-ratec\Scripts\python.exe ratec_hub.py recover

O backup contém banco consistente e os vídeos referenciados, não tokens. Mantenha
privado; a restauração pode ser conferida com --root CAMINHO_DO_BACKUP list, sem publicar.
Ao operar com dados reais, pare o worker antes de substituir o diretório. Nunca restaure
um backup antigo para reenviar sem reconciliar o histórico remoto. Os estados bloqueados
antes do envio podem ser retomados manualmente após corrigir configuração.
Envio com resultado incerto ou interrompido fica em needs_review e não é reenviado
automaticamente, inclusive após reiniciar o worker. Confira o ID remoto e a conta.
A recuperação verifica envios parados há duas horas ou mais; o worker contínuo
executa essa recuperação quando o modo live está habilitado.
