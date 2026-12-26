# Segurança e operação do RATEC AI HUB

## Ação imediata recomendada
1. O repositório atual está público. Considere torná-lo **privado** em GitHub: Settings → General → Change repository visibility.
2. Revise histórico Git, Actions logs, artefatos e arquivos versionados para procurar tokens, IDs pessoais, dados de assinantes e informações operacionais.
3. Se qualquer token/chave tiver aparecido em commit, log ou artefato, revogue-o e gere outro no provedor correspondente. Não cole credenciais no chat nem em issues/commits.
4. Não envie arquivos .env, tokens, cookies, arquivos de sessão ou backups com dados pessoais.
5. Mantenha secrets em GitHub Actions Secrets ou em um secret manager. Variáveis não secretas podem ficar em Actions Variables.

## Observação sobre o cofre atual
O módulo cofre.py implementa criptografia própria baseada em SHA-256/HMAC e uma chave derivada do token do Telegram. Criptografia própria deve ser tratada como dívida técnica: antes de ampliar o uso, substituir por uma construção autenticada e padronizada (por exemplo, AES-GCM ou ChaCha20-Poly1305 via biblioteca mantida), com versionamento, rotação de chave e migração testada. Não remover nem reescrever o cofre no mesmo passo da migração sem plano de recuperação dos tokens existentes.

## Política para novos arquivos
- Nunca versionar arquivos .env, credenciais, tokens ou chaves privadas.
- Não registrar cabeçalhos Authorization, URLs assinadas, tokens OAuth ou conteúdo privado de mensagens.
- Minimizar dados pessoais e definir retenção/expurgo.
- Proteger webhooks com validação de assinatura e segredo.
- Usar permissões mínimas nos tokens e apps de cada plataforma.
- Separar credenciais de homologação e produção.

## Importante
Adicionar padrões ao .gitignore não remove arquivos já versionados nem apaga o histórico. Antes de remover arquivos versionados ou reescrever histórico, revisar o impacto e fazer backup seguro.