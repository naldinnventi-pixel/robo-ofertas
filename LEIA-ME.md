# Robô de Ofertas Mercado Livre — grupo com Tópicos

Um grupo só no Telegram, dividido em tópicos (Placas de Vídeo, Processadores, Periféricos...).
O robô publica as ofertas sem som no tópico correspondente. Cada pessoa pode optar por avisos no privado apenas dos interesses escolhidos.

## Arquivos
| Arquivo | Para que serve |
|---|---|
| `topicos.txt` | Lista de tópicos (`placas = 🎮 Placas de Vídeo`). O robô cria os que faltarem |
| `ofertas.csv` | Suas ofertas. `categoria` = nome da esquerda do topicos.txt, ou vazia para o robô adivinhar pelo título |
| `bot.py` | O robô |
| `estado.json` | Criado sozinho (id do grupo e dos tópicos). Não precisa mexer |
| `.github/workflows/postar.yml` | Agenda o robô de graça no GitHub (a cada 30 min) |

## Preparar o grupo (nesta ordem)
1. Telegram → Novo grupo → dê um nome → crie.
2. No grupo: Editar → ligue **Tópicos**.
3. Administradores → Adicionar → seu robô, com **Gerenciar tópicos** e **Publicar/Enviar mensagens** ligados.
4. Mande qualquer mensagem no grupo (ajuda o robô a achar o grupo).
5. Em Permissões, desligue "Enviar mensagens" para membros se quiser que só o robô poste.

## Ligar no GitHub
1. Repositório **privado** com estes arquivos (inclusive a pasta `.github`).
2. *Settings → Secrets and variables → Actions*: crie `TELEGRAM_TOKEN`.
3. *Actions → Postar oferta → Run workflow*. Na primeira vez ele acha o grupo e cria os tópicos.
   Se disser que não achou o grupo: mande outra mensagem no grupo e rode de novo em até 24h,
   ou crie o secret `TELEGRAM_GRUPO` com o id do grupo.

## Busca automática de ofertas (Mercado Livre)
Quando a fila está curta, o robô pesquisa no ML as palavras de cada tópico (veja `topicos.txt`),
pega só produtos NOVOS com pelo menos 20% de desconto, monta o seu link e posta. Não repete produto por 7 dias.

Secrets necessários (Settings → Secrets and variables → Actions):
| Secret | O que colocar |
|---|---|
| `ML_LINK_AFILIADO` | UM link de afiliado qualquer gerado no seu painel (ex: https://mercadolivre.com/sec/xxxx) |
| `ML_APP_ID` e `ML_SECRET` | Do app grátis criado em developers.mercadolivre.com.br (redirect: https://www.google.com) |
| `ML_CODE` | Só se o log disser "Token ML recusado": código TG-... da autorização (vale ~10 min) |

Ajustes (no arquivo `.github/workflows/postar.yml`): `DESCONTO_MINIMO`, `POR_RODADA`.
Para desligar a busca: adicione `BUSCA_AUTOMATICA: "0"`.
⚠️ O `estado.json` guarda o acesso à API do ML: mantenha o repositório PRIVADO.

## Adicionar ofertas pelo celular (jeito fácil)
Mande no PRIVADO do seu robô (configure TELEGRAM_DONO antes; o primeiro assinante não vira administrador):
```
Placa de Vídeo RTX 4060 8GB
de 2399,90 por 1899,90
cupom GAMER10            (opcional)
categoria placas         (opcional)
https://mercadolivre.com/sec/SEU-LINK
```
Pode mandar com a FOTO do produto (a mensagem vira legenda): o post sai com a foto.
Na próxima rodada (até 30 min) ele confirma "✅ Na fila" e posta no tópico certo.
Configure o secret `TELEGRAM_DONO` com o seu ID do Telegram para os comandos administrativos.

## Alertas pessoais no Telegram

- Abra o bot no privado e envie `/start`; marque categorias ou siga modelos com `/seguir RTX 4060`, `/seguir Ryzen 5 5600`, `/seguir air fryer`.
- Para receber somente produtos específicos, deixe as categorias desmarcadas. Categorias e modelos combinam por **OU**.
- `/meusalertas` mostra suas escolhas; `/remover RTX 4060` retira um modelo; `/silenciar` e `/som` controlam o áudio do aviso; `/parar` remove preferências e fila de avisos.
- O grupo continua com todos os tópicos. O envio silencioso não força a configuração de notificação do aparelho; o participante pode silenciar o grupo por completo.
- A cópia do post chega uma única vez por publicação para cada assinante correspondente. Limite do Telegram (429) adia a entrega para uma rodada futura; a fila tem validade de 48 horas e limite de 5.000 itens. Se o bot for bloqueado, a assinatura é removida. Falhas de entrega não garantem reenvio ou leitura.
- Preferências e fila são guardadas na seção cifrada existente; não registre IDs nem termos em logs.
- Execute `boas_vindas.py` no ambiente autorizado após integrar a mudança para atualizar a mensagem fixada.

Também dá para editar o `ofertas.csv` direto.

## Adivinhar a categoria
Com a categoria vazia, o título decide: "RTX/RX/GeForce" → Placas de Vídeo, "Ryzen/Core i5" → Processadores,
"SSD/NVMe" → Armazenamento, "mouse/teclado/headset" → Periféricos, etc. O que não encaixar vai para Achadinhos Gerais.

## No computador
```
cp .env.exemplo .env      # preencha o token
python bot.py --teste     # prévia, sem enviar
python bot.py --loop 30
```

## Os 3 bots
| Bot | O que faz | Liga/desliga |
|---|---|---|
| Mercado Livre | Garimpa as vitrines de afiliado e posta no grupo | variável `BUSCA_ML` (0 desliga) |
| Shopee | Busca pela API oficial de afiliados e posta no grupo | variável `BUSCA_SHOPEE` (0 desliga) |
| TikTok (`tiktok_bot.py`) | Escolhe o produto com mais chance de dar comissão, faz o vídeo de achadinho, escreve a legenda e manda pro TikTok. Lê as visualizações e passa a preferir as categorias e ganchos que mais dão certo | horários na variável `TIKTOK_HORARIOS` (padrão `7,12,19,21`) |

Os três rodam dentro do mesmo "Postar oferta" (o cron-job.org já dispara a cada 30 min), pra gastar menos minutos.
Variáveis ficam em *Settings → Secrets and variables → Actions → aba Variables*.

### Conectar o TikTok (uma vez só)
1. Crie um app em developers.tiktok.com (produtos: Login Kit + Content Posting API; escopos user.info.basic,
   video.upload, video.publish, video.list; Redirect URI `https://www.google.com/`).
2. Secrets: `TIKTOK_CLIENT_KEY` e `TIKTOK_CLIENT_SECRET`.
3. Mande `/tiktok` no privado do robô no Telegram, siga o link e mande de volta o endereço da página do Google.
- Modo `rascunho` (padrão): o vídeo cai na caixa de entrada do TikTok; você toca em Publicar (e pode marcar o produto do TikTok Shop).
- Modo `direto` (variável `TIKTOK_MODO=direto`): posta sozinho. Público só depois que o TikTok aprovar o app.

### Tokens e repositório público
Os tokens (ML, TikTok) ficam CIFRADOS no `estado.json` (chave derivada do `TELEGRAM_TOKEN`, ver `cofre.py`).
Por isso o repositório pode ser público: no GitHub, repositório público tem minutos de Actions grátis e sem limite.
