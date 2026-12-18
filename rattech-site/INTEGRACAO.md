# RATTECH — atendimento por WhatsApp

Este complemento é destinado ao site existente https://rattech.netlify.app/. **Não faça deploy desta pasta isoladamente no projeto já publicado.** Ela não contém a página inicial, imagens e demais páginas existentes.

## Publicação controlada

1. Faça backup integral do conteúdo publicado e identifique a pasta de publicação ou repositório original.
2. Incorpore apenas a pasta `atendimento/` na raiz dessa pasta. Preserve todos os arquivos existentes, rotas e configurações. Crie primeiro um deploy de prévia e teste o formulário em celular e computador.
3. Depois de verificar a prévia, adicione na navegação ou botão de atendimento a URL `/atendimento/`. Corrija os contatos da RATTECH para o número comercial confirmado, +55 (79) 99668-0998, e os links WhatsApp para `https://wa.me/5579996680998`. Valide que não alterou contatos de outros projetos.
4. Publique somente após verificar a navegação original, o formulário, o número e o plano/quota do Netlify. Nenhum plano pago foi contratado pelo desenvolvimento.

## Como funciona nesta etapa

O formulário estático monta uma mensagem estruturada e abre o WhatsApp do cliente. O cliente deve conferir e enviar. Não há armazenamento remoto no formulário, envio automático, captura de senhas, API paga, upload de arquivos ou uso de dados reais nos testes. Sem JavaScript, o formulário permanece desabilitado e oferece o link direto ao WhatsApp. O WhatsApp Business instalado no celular pode receber o texto normalmente; ele sozinho **não envia eventos de webhook à central RATEC**.

Após publicar a página, configure no aplicativo WhatsApp Business, se desejar, uma saudação para clientes (em Ferramentas comerciais), sem habilitar API/programas não oficiais:

"Olá! Seja bem-vindo à RATTECH. Para organizar seu atendimento, conte o que precisa em https://rattech.netlify.app/atendimento/ . Se preferir, descreva seu problema por aqui. Não envie senhas ou documentos."

A mensagem de saudação só deve ser configurada após confirmar que o link está funcionando. A configuração é feita pelo responsável da conta no próprio aplicativo; não foi habilitada automaticamente.

## Integração futura, preservando o número

A Cloud API oficial da Meta exige identificação da conta empresarial, app e permissões válidas, ID do número (diferente do telefone), token de acesso, segredo do app e webhook HTTPS público. O modo de coexistência com o aplicativo Business depende de elegibilidade e do fluxo de cadastro oferecido pela Meta. **Não desconecte, migre ou apague o número existente para fazer testes.** Comece com número de testes da Meta. Valide custo e disponibilidade antes de ativar produção.

A central possui o modo `RATEC_SUPPORT_INTAKE_MODE=whatsapp_handoff` e reconhece o cabeçalho do formulário. Uma mensagem estruturada recebida no canal WhatsApp vira um chamado com o nome informado (não verificado), serviço, descrição, contexto e prazo. O contato de retorno vem do remetente fornecido pela API. Se já há um chamado WhatsApp aberto, o relato é anexado e não há um segundo pedido de preenchimento pendente. A resposta de redirecionamento aponta apenas para /atendimento/, sem token de acesso. No Messenger, se o cliente mudar para WhatsApp, pode haver dois registros: não vinculamos contatos entre canais sem verificação.

Variáveis de produção, **somente após** homologação:
- `RATEC_SUPPORT_SITE_URL=https://rattech.netlify.app`
- `RATEC_SUPPORT_INTAKE_MODE=whatsapp_handoff`
- `RATEC_SUPPORT_SEND_ENABLED=0` durante testes.
- `RATEC_SUPPORT_OWNER_ALERTS_ENABLED=0` durante testes.
- `RATEC_SUPPORT_ADMIN_ORIGIN`: origem HTTPS separada e protegida do painel privado, se quiser habilitar alertas com links. Não usar o domínio público estático como painel.
- Credenciais Meta e ID do número, obtidos por configuração segura. Nunca colocar no site estático ou no Git.

A página estática não é um webhook e não deve receber dados da API. O servidor de demonstração local permanece em 127.0.0.1, sem portas públicas. A rota HTTPS de webhook e a implantação segura precisam ser homologadas à parte. Nenhuma API real foi ativada. Nenhum envio automático ocorreu.

## Testes
- `node --test tests/test_rattech_site.mjs`
- `python -m unittest discover -s tests -p test_ratec_support.py -v`

Os testes são locais, com dados fictícios; nenhum cliente ou número real recebe mensagens.
