# RATTECH — integração exclusiva do WhatsApp Business

## Estado em 18/12/2026

- Site em produção: https://rattech.netlify.app/atendimento/
- Telefone comercial confirmado: +55 (79) 99668-0998.
- Executável de demonstração no Windows: `saida/atendimento/RATEC-Atendimento-Teste.exe`; autoteste aprovado.
- Novo módulo `ratec_whatsapp.py` testado em Python, inclusive no Windows. Não modifica os módulos antigos do bot de ofertas nem arquivos de outros projetos.
- API oficial **ainda não ativada**. Testes com dados fictícios, sem enviar mensagem ou instalar serviços. Não houve migração/registro do telefone comercial. Autorização da Meta pendente.

## Rodar testes sem internet ou credenciais

Na pasta de desenvolvimento RATEC:

```powershell
.\.venv-ratec\Scripts\python.exe -m unittest discover -s tests -p test_ratec_support.py -v
.\.venv-ratec\Scripts\python.exe -m unittest discover -s tests -p test_ratec_whatsapp.py -v
```

O teste assina localmente uma notificação fictícia de WhatsApp, valida o token/challenge, rejeita assinatura adulterada, conta diferente, duplicação e eventos de Facebook, confirma relatório privado e simula redirecionamento ao site. Nenhum token real é necessário.

## Pré-requisitos da produção

1. Confirmar conta empresarial Meta e configuração da Cloud API, preferencialmente com número de teste da Meta. O telefone existente só deve ser conectado após confirmação de elegibilidade no fluxo oficial de coexistência (uso simultâneo do app WhatsApp Business e Cloud API). Não apagar conta/histórico, não registrar o número em fluxo que substitua o app. Se coexistência não estiver disponível, discutir alternativas antes de conectar.
2. Definir e proteger uma pasta de dados dedicada ao atendimento. Se for continuar a base do executável Windows, usar a pasta `%LOCALAPPDATA%\RATEC\Atendimento` da conta Windows que o executa; não copiar chaves nem dados para o Git. Encerre o demo antes de iniciar o runtime para evitar disputa de portas. Se usar pasta nova, inicialize-a com `ratec_support.py --data-dir CAMINHO init`.
3. Fornecer com segurança, apenas no computador, as variáveis `RATEC_SUPPORT_WA_PHONE_ID` (ID Meta, não telefone comercial), `RATEC_SUPPORT_META_APP_SECRET`, `RATEC_SUPPORT_VERIFY_TOKEN` (mín. 20 caracteres), `RATEC_SUPPORT_WA_TOKEN` e `RATEC_SUPPORT_GRAPH_VERSION`. Usar gerenciador de segredos ou variáveis de processo; não colar em chat, histórico ou repositório. O modo exclusivo ignora PAGE_ID e PAGE_TOKEN.

Checar presença/configuração local offline:

```powershell
.\.venv-ratec\Scripts\python.exe ratec_whatsapp.py --data-dir CAMINHO status
```

Checa apenas formato/presença, não confirma validade de credenciais ou disponibilidade do endpoint público.

## Isolamento do receptor

```powershell
.\.venv-ratec\Scripts\python.exe ratec_whatsapp.py --data-dir CAMINHO serve
```

- Painel local: http://127.0.0.1:8766/admin (requer senha de administrador).
- Receptor local: http://127.0.0.1:8767/webhook (somente esta rota; não aceita painel, formulário ou outras rotas).
- Ambas portas são loopback. Não abrir portas no roteador/Firewall, não expor o serviço de administração, não encaminhar a porta 8766. Ainda é preciso provisionar endereço público HTTPS e proxy seguro, com certificado e encaminhamento SOMENTE a 8767/webhook, limites de requisições e logs sem PII/segredos. A escolha de infraestrutura e custo não foi aprovada nem implantada; não usar túnel temporário como serviço permanente.
- Após HTTPS seguro disponível, informar a URL pública exclusiva terminada em /webhook e token correspondente no painel Meta, verificar challenge, inscrever messages e validar com conta/número de teste. Conferir configurações de privacidade, retenção/bloqueio, tratamento de dados e disponibilidade antes de receber dados reais.
- Inicialmente fazer homologação exclusivamente em modo recebimento, sem `--dispatch`. Envio real só é possível quando `--dispatch`, token e versão Graph válidos e `RATEC_SUPPORT_SEND_ENABLED=1` forem configurados explicitamente. Responde a chamados dentro da janela conservadora de atendimento, com URL pública correta e sem referências privadas. Não despacha Facebook, campanhas ou alertas Telegram neste runtime. Revise os termos e preços aplicáveis antes de habilitar.
- O runtime não substitui uma plataforma de atendimento hospedada 24h: deve permanecer ligado e com conexão funcional para receber. Reversão: encerre o processo; o site publicado e o WhatsApp Business do celular não são alterados.

## Limitações

A central de demonstração opera localmente e gera hipóteses técnicas, não diagnósticos definitivos. A página do Netlify prepara a mensagem no WhatsApp e requer que o cliente confirme o envio. Os relatórios automáticos começam quando o webhook real estiver ativado e validado. Nenhuma garantia de coexistência, gratuidade definitiva ou operação contínua até aprovação da Meta e homologação do transporte HTTPS.

Referência oficial: https://developers.facebook.com/documentation/business-messaging/whatsapp/overview
