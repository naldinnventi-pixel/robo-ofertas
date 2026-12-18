# RATEC — conferência automática de ofertas

O módulo `ratec_verify.py` conecta a planilha já usada pelo bot ao produtor
local de vídeos. Lê a planilha e um cadastro de mídias autorizadas, consulta
o produto, cria um manifesto de conferência novo e, opcionalmente, produz e
agenda vídeos sem chamar APIs de publicação. O robô de ofertas original
continua independente: o módulo não modifica ofertas.csv, estado.json nem
suas rotinas de postagem.

## Cadastro privado de mídias (feito uma vez por produto/link)

Crie `ratec-data/registro-midias.json` junto das suas mídias locais. Exemplo
fictício; substitua pelos IDs, links e arquivos autorizados de verdade:

    [
      {
        "product_id": "MLB123456789",
        "link_afiliado": "https://meli.la/EXEMPLO",
        "rights_confirmed": true,
        "photo": "produtos/placa.jpg"
      },
      {
        "product_id": "shp_123456789",
        "link_afiliado": "https://shope.ee/EXEMPLO",
        "rights_confirmed": true,
        "image_url": "https://down-br.img.susercontent.com/EXEMPLO"
      }
    ]

O cadastro vincula o ID exato àquele link de afiliado e a uma mídia que você
possui ou tem permissão para usar em anúncios. Não é uma licença automática.
Para links curtos do Mercado Livre, cabe ao cadastro atestar que o link
corresponde ao ID, pois a rotina não segue redirecionamentos para tentar
descobrir o destino. Para Shopee, o link também precisa coincidir com o retorno
da API. Use IDs do campo ml_id na planilha, no formato MLB... ou shp_....

Escolha exatamente um campo: photo local ou image_url autorizada. Se image_url
for informada, o arquivo só é obtido quando o mesmo endereço HTTPS consta
na resposta da loja e pertence aos domínios de mídia permitidos. O arquivo é
limitado, decodificado, convertido em JPEG sem metadados e salvo em
`ratec-data/verified-media/`. Outros hosts e redirecionamentos são rejeitados.
Opcionalmente, voice aponta para uma gravação local autorizada relativa ao
cadastro. Não versionar esse cadastro ou as mídias.

## Credenciais (nunca em comandos, manifestos ou commits)

- RATEC_ML_ACCESS_TOKEN: access token do aplicativo Mercado Livre autorizado.
  Consultamos os recursos oficiais /items/{item_id} e
  /items/{item_id}/sale_price?context=channel_marketplace. O segundo usa o
  preço de venda do canal, sem parâmetros de fidelidade ou quantidade.
  Documentação: https://developers.mercadolivre.com.br/pt_br/autenticacao-e-autorizacao/api-de-precos
- SHOPEE_APP_ID e SHOPEE_SECRET: credenciais da API de afiliados já utilizada
  pelo robô. A consulta assinada productOfferV2 reutiliza a estrutura de busca
  por palavra-chave do coletor; exige correspondência exata do item e link.
  Uma oferta pode não aparecer na primeira página; nesse caso é excluída.

Configure no ambiente local em que o processo roda. Não usamos os tokens
cifrados no estado.json e não renovamos tokens do robô original. O acesso ao
produto, detalhes de estoque e preço pode depender das permissões do app.
Sem autorização, a conferência falha de forma conservadora. Não é preciso
comprar IA externa. Não foram consultadas as credenciais reais nesta etapa.

## Ver em modo planejamento (sem rede, sem escrever arquivos)

Na branch de desenvolvimento, após instalar o ambiente de RATEC_LOCAL.md:

    .\.venv-ratec\Scripts\python.exe ratec_verify.py --csv ofertas.csv --registry ratec-data\registro-midias.json

O relatório mostra contagens de candidatos e motivos de exclusão, sem links,
tokens ou respostas de erro brutas. O limite de conferências por execução é
12 por padrão, configurável de 1 a 30 com --max-checks.

## Consultar e gerar o manifesto

    .\.venv-ratec\Scripts\python.exe ratec_verify.py --csv ofertas.csv --registry ratec-data\registro-midias.json --check

A saída padrão é ratec-data/reviews-auto.json. Cada execução substitui
atomicamente esse snapshot automático; uma falha não reaproveita confirmação
anterior. O manifesto manual continua separado. Se quiser outro nome, use
--output para um arquivo JSON na mesma pasta do cadastro.

A rotina exige preço idêntico ao da planilha, moeda BRL, item compatível,
produto novo/ativo e estoque confirmado quando a API Mercado Livre fornece
esse dado. Anúncios com variações, cupons e preços distintos são deixados para
revisão manual. Para Shopee o preço mínimo precisa coincidir com o máximo;
não interpretamos priceDiscountRate como prova do preço de referência.
A listagem Shopee não garante estoque no checkout. Preços da API são tratados
como decimais, sem o formato de milhares da planilha. Se o preço mudar, a rotina
não altera a planilha nem inventa outro preço de anúncio: espera uma atualização
válida pelo coletor. A validade configurável é de 1 a 24 horas, padrão 8.

## Conferir, renderizar e agendar no mesmo processo (sem enviar)

    .\.venv-ratec\Scripts\python.exe ratec_verify.py --csv ofertas.csv --registry ratec-data\registro-midias.json --check --prepare --target youtube:RATEC --made-for-kids no --limit 3

Use --narrate para voz portuguesa local do Windows ou opção Piper descrita em
RATEC_LOCAL.md; sem narração a informação é apresentada na tela. O comando
utiliza o agendamento do módulo ratec_batch.py; se não houver horário válido,
não gera a mídia. O modo prepare não ativa o worker live e o padrão permanece
privado. Para programar essa conferência no Agendador de Tarefas do Windows,
use a pasta do projeto como diretório de trabalho e o Python do ambiente
virtual como executável. Não registre credenciais nos argumentos da tarefa.

## Reconsulta antes de publicar

As tarefas originadas do manifesto automático armazenam o ID do produto, preço,
link e preço de referência exibido como um registro vinculado à fila SQLite,
preservado também no backup. Quando o worker novo roda em --live e a conta
está habilitada, ele reconsulta a oferta antes do envio. Preço alterado,
referência diferente, credencial ausente ou falha de API bloqueiam a tarefa.
Sem --live não há reconsulta nem publicação. O painel indica o motivo do bloqueio.

Essa proteção cobre somente as novas tarefas com registro automático, não
tarefas antigas/manuais e não os workflows antigos de publicação. A validade
ainda se aplica às tarefas em lote conferidas manualmente. A reconsulta reduz o
risco de um preço antigo, mas não garante que estoque, preço, cupom ou frete
permaneçam iguais durante o upload ou após a publicação.

Testamos os contratos com respostas simuladas, o pipeline com renderização MP4
real e o bloqueio de preço divergente sem enviar mensagens. As credenciais reais
e a disponibilidade dos endpoints nas contas do responsável precisam ser
homologadas; Amazon e KaBuM! ainda dependem de revisão manual.
