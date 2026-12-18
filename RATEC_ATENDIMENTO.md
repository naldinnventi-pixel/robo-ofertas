# RATEC | Central de atendimento

Módulo isolado do bot de ofertas, editor, publicação e Studio Passivo. A base inicial é determinística e auditável, sem consumo de API paga. Não usa IA generativa neste estágio; não fornece diagnóstico definitivo nem orçamento automático.

## Teste no Windows

Compile com `powershell -ExecutionPolicy Bypass -File tools/build_ratec_support.ps1` na cópia de desenvolvimento RATEC. O comando executa também um autoteste do próprio binário, usando um banco temporário e HTTP local. O comando só instala dependências no ambiente `.venv-ratec`, executa testes e gera `saida/atendimento/RATEC-Atendimento-Teste.exe`. Execute o arquivo como usuário normal. Abra o formulário, crie um chamado fictício, copie a senha do administrador no aplicativo e abra o painel (usuário **admin**). O banco e configuração ficam em `%LOCALAPPDATA%/RATEC/Atendimento`, separados de qualquer outro projeto. Fechar o aplicativo encerra o servidor de teste. O aplicativo não despacha mensagens.

## Teste com Python

```powershell
.\.venv-ratec\Scripts\python.exe -m pip install cryptography
.\.venv-ratec\Scripts\python.exe ratec_support.py init
.\.venv-ratec\Scripts\python.exe ratec_support.py serve
```

Abra http://127.0.0.1:8766/atendimento e http://127.0.0.1:8766/admin. O usuário é admin; a senha aleatória está no arquivo de configuração local criado pelo comando init. Não envie a senha, o token de verificação ou a chave de criptografia a ninguém e não versione o arquivo. O servidor só escuta em loopback. Os dados de CLI ficam em ratec-data/support, ignorado pelo Git. Para ver/encerrar um chamado via CLI: `ratec_support.py list`, `ratec_support.py report ID`, `ratec_support.py resolve ID`. Relatório também pode ser baixado individualmente pelo painel.

## Site da RATTECH

O complemento estático para o site existente está em `rattech-site/atendimento/`. Leia `rattech-site/INTEGRACAO.md` antes de publicar. O modo WhatsApp handoff não depende da API para criar a mensagem, mas só registra relatórios automaticamente após o webhook oficial receber a mensagem. Não publique a pasta isolada sobre o site existente.

## Conexão Meta: habilitar somente após homologação

1. Ter App da Meta, WhatsApp Business Cloud API (número/ID) e Página Facebook inscrita no Messenger, permissões/tokens válidos. Usar a versão Graph API atualmente suportada no seu app.
2. Provisionar domínio e proxy HTTPS com controle de tráfego, monitoramento, isolamento de administração, proteção contra força bruta e retenção de dados. Não publicar diretamente este servidor HTTP de desenvolvimento; mantenha a escuta loopback e use proxy apropriado. Configure rota /webhook e /atendimento; restrinja /admin a operadores autorizados. Validar LGPD, política de privacidade, retenção, exclusão e backup antes de usar dados reais.
3. Configure **localmente**, não no Git ou no chat, as variáveis RATEC_SUPPORT_META_APP_SECRET, RATEC_SUPPORT_WA_PHONE_ID, RATEC_SUPPORT_PAGE_ID e RATEC_SUPPORT_VERIFY_TOKEN. O token de verificação deve ter ≥20 caracteres e corresponder ao painel Meta. Configure o webhook /webhook, verificação GET e assinaturas X-Hub-Signature-256 para POST de cada evento. Apenas processa contas explicitamente cadastradas. Eventos sem assinatura válida não entram.
4. Configure RATEC_SUPPORT_SITE_URL (origem HTTPS pública, sem caminho), RATEC_SUPPORT_GRAPH_VERSION, RATEC_SUPPORT_WA_TOKEN e/ou RATEC_SUPPORT_PAGE_TOKEN. Até ativar RATEC_SUPPORT_SEND_ENABLED=1, nenhum envio ocorre. A fila envia uma resposta de redirecionamento por chamado aberto, somente dentro da janela conservadora de 24h e nunca fora dela. Não envia templates, campanhas ou mensagens promocionais. Caso a entrega seja ambígua, exigir revisão; não repetir automaticamente.
5. Para despachar automaticamente a fila, após homologação execute `ratec_support.py serve --dispatch` com as variáveis necessárias. Para uma execução manual, `ratec_support.py send-pending`. Sem credenciais ou site verificado, não habilite.
6. Opcional: configure RATEC_SUPPORT_OWNER_ALERTS_ENABLED=1, RATEC_SUPPORT_OWNER_BOT_TOKEN e RATEC_SUPPORT_OWNER_CHAT_ID para uma conversa **privada** de proprietário já autorizada. A central manda protocolo e link protegido ao gerar/atualizar chamado; o relatório completo fica no painel, não no Telegram. Também há `ratec_support.py send-owner-alerts`. Nunca reutilize o bot público de ofertas. O envio permanece desabilitado por padrão.

## Escopo e cuidados

- Site, WhatsApp e Messenger; texto, nome informado pelo WhatsApp ou formulário, canal, data, contato privado, histórico recente até 25 relatos, protocolo e relatório. Não baixa anexos. Duplicatas de webhook são ignoradas.
- Categorias iniciais: sistema de padaria, sem vídeo, boot Windows, energia/bateria, rede, desempenho, desenvolvimento de software e triagem geral. A base está em ratec_support_kb.py e deve crescer com casos revisados e desidentificados. Não cobre todos os defeitos possíveis; sintomas são hipóteses para validação pelo profissional.
- SQLite guarda mensagens/contato/relatórios criptografados com Fernet e identificadores indexados por HMAC. A chave fica em arquivo local protegido conforme ACL da máquina; isso não substitui segurança de disco, backup criptografado, controle de acessos, política de retenção ou criptografia do volume. Não perder a chave. Não há leitura pública de relatórios.
- Produção ainda precisa de homologação com contas de teste Meta, HTTPS/domínio, política de privacidade e consentimento, controles operacionais, autenticação apropriada e revisão da segurança. API real e contas sociais não foram ativadas. Não se deve prometer disponibilidade, cobertura total nem custos zero de terceiros.

## Testes

`python -m unittest discover -s tests -p test_ratec_support.py -v`

Os testes não usam tokens reais, não contatam Meta/Telegram e não renderizam vídeos. CI existente roda em Linux e Windows.
