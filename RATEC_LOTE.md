# RATEC — lote de vídeos a partir da planilha de ofertas

O novo módulo `ratec_batch.py` lê o formato já usado pelo robô (ofertas.csv)
sem modificar a planilha, o bot, a fila antiga ou estado.json. As ofertas
são selecionadas por desconto **confirmado** quando houver e intercaladas
por categoria. Há três aberturas criativas (produto, preço e economia), com
ritmos diferentes, cards reposicionados e ajuste de texto para nomes longos.

## 1. Conferência de origem

Uma oferta precisa corresponder a uma entrada de um manifesto JSON local.
O manifesto pode ser criado automaticamente pelo novo verificador de preço upstream,
conforme [RATEC_VERIFICACAO.md](RATEC_VERIFICACAO.md), ou manualmente. O lote
sozinho não consulta as lojas. Não utilize um
preço verificado em outro dia, nem declare licença de mídia que não possui.

Exemplo fictício (substitua link, preço e datas pelos dados conferidos):

    [
      {
        "link_afiliado": "https://meli.la/EXEMPLO",
        "verified_price": "1299.90",
        "verified_old_price": "1999.90",
        "checked_at": "2026-12-18T09:00:00-03:00",
        "valid_until": "2026-12-18T22:00:00-03:00",
        "photo": "produtos/placa.jpg",
        "rights_confirmed": true
      }
    ]

O caminho de foto (PNG/JPEG/WebP) deve ser relativo à pasta do manifesto.
A foto precisa ser real do produto e ter permissão de uso. Opcionalmente,
inclua `voice` com um caminho local para narração WAV/MP3/M4A.
As imagens e narrações não são baixadas de URLs da planilha. Mantenha o
manifesto e as mídias em pasta privada, fora dos arquivos versionados.

A planilha existente aceita `titulo`, `categoria`, `preco_por`, `preco_de`,
`link_afiliado`, `ml_id`. O link precisa coincidir exatamente com o da
conferência; os preços precisam ser iguais após normalização monetária.
O preço anterior só aparece no vídeo quando também foi confirmado.
Validade máxima de 24 horas desde a conferência, com pelo menos 10 minutos
de margem antes do agendamento. Isso não garante estoque/preço até o envio;
o consumidor deve conferir as condições. A legenda explicita o link de afiliado.

## 2. Simular (sem renderizar, sem criar a fila e sem enviar)

Na branch de desenvolvimento, após instalar o ambiente local de edição
descrito em [RATEC_LOCAL.md](RATEC_LOCAL.md):

    .\.venv-ratec\Scripts\python.exe ratec_batch.py --csv ofertas.csv --reviews ratec-data\reviews.json --limit 3

O relatório lista ofertas elegíveis e razões de exclusão sem imprimir os links.

## 3. Produzir e agendar apenas as ofertas elegíveis

    .\.venv-ratec\Scripts\python.exe ratec_batch.py --csv ofertas.csv --reviews ratec-data\reviews.json --prepare --target youtube:RATEC --made-for-kids no --limit 3

O modo prepare gera o MP4 local e o coloca na fila. Não chama APIs de publicação.
O padrão é privado; configure --privacy public apenas para o destino homologado
que realmente deve receber publicações públicas. Para várias redes, acrescente
--target instagram:RATEC, por exemplo, como argumento separado, respeitando
a visibilidade exigida. A classificação infantil deve corresponder ao público real.

As janelas de publicação são experimentais até que métricas próprias sejam
fornecidas por --metrics metricas.json no formato de RATEC_PUBLICACAO.md.
Se não houver horário válido antes do vencimento, o vídeo não é gerado/agendado.
O lote produz no máximo 10 ofertas por execução. A opção --narrate usa uma voz
portuguesa local (Windows) ou a gravação informada no manifesto; para Piper,
informe --piper-exe e --piper-modelo conforme o guia de produção local.
Sem narração configurada, gera vídeo com informações na tela e áudio silencioso.
Nenhum modelo pago é usado.

A mesma oferta (identidade de produto na loja ou link, mais preço) não entra
novamente para a mesma rede/conta, ainda que tenha sido renderizada de novo.
Preços diferentes são tratados como ofertas diferentes. Uma mudança de link
sem identificador de produto pode ser interpretada como nova oferta. O histórico
é preservado mesmo após cancelamento, para não republicar por engano.

## 4. Acompanhar e operar

    .\.venv-ratec\Scripts\python.exe ratec_hub.py dashboard
    .\.venv-ratec\Scripts\python.exe ratec_hub.py run

O worker bloqueia promoções expiradas antes de iniciar o envio real e não
permite que elas sejam reativadas pelo retry-blocked. A base SQLite inclui
o vínculo de origem e validade nos backups, sem alterar registros existentes.
O bloqueio usa a validade conferida, não uma consulta em tempo real.
Verifique os preços e permissões das contas antes de habilitar o worker live;
as rotinas de postagem antigas continuam independentes.
