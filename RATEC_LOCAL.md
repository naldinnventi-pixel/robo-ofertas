# RATEC — renderização local no Windows

A máquina do usuário pode fazer a produção em lote sem API de edição ou síntese de fala paga. Esta etapa trabalha com arquivos locais, não acessa contas de redes sociais, não agenda e não publica.

## Instalação

Na cópia da branch de desenvolvimento do projeto, abra o PowerShell normal e execute:

    .\tools\setup_ratec_windows.ps1 -InstalarWinGet

O script usa os pacotes identificados no catálogo WinGet: Python 3.12 e Gyan.FFmpeg. Ele cria um ambiente virtual exclusivo (.venv-ratec) e imprime as vozes portuguesas instaladas. O Windows pode exigir que você aceite os termos ou autorize a instalação. Se o PATH ainda não estiver atualizado, abra uma nova janela e execute novamente. Se instalar Python e FFmpeg manualmente, rode sem -InstalarWinGet.

## Gerar um vídeo

Crie oferta.json com dados reais e autorizados:

    {"title":"Placa de vídeo RTX 4060","price":1899.90,"store":"Mercado Livre","cta":"Confira as condições no grupo RATEC"}

Com uma imagem real do produto e narração da voz portuguesa do Windows:

    .\.venv-ratec\Scripts\python.exe ratec_local.py --input oferta.json --output saida\oferta.mp4 --foto produto.jpg

Você também pode usar voz gravada e música local de licença compatível:

    .\.venv-ratec\Scripts\python.exe ratec_local.py --input oferta.json --output saida\oferta.mp4 --foto produto.jpg --voz narracao.wav --trilha musica.mp3

Acrescente `--clipe produto.mp4` para usar uma filmagem local do produto nas duas primeiras cenas; a mídia se movimenta dentro do quadro, sem aproximar os textos. O áudio original do clipe é substituído pela mixagem. Use apenas filmagens autorizadas.

A narração pode ser customizada com o campo JSON "narration". Se não houver voz portuguesa instalada, adicione uma nas configurações de fala do Windows, use uma gravação licenciada ou a opção abaixo. O renderizador se recusa a usar voz de outro idioma automaticamente.

## Voz neural offline (opcional)

Piper é uma alternativa que pode ser instalada localmente. Obtenha o executável de uma fonte oficial [OHF-Voice/piper1-gpl](https://github.com/OHF-Voice/piper1-gpl) e um modelo português com licença verificada, inclusive para uso comercial. Não baixe um modelo de voz aleatório. Alguns modelos possuem restrições próprias. Mantenha o ONNX e seu JSON juntos.

    .\.venv-ratec\Scripts\python.exe ratec_local.py --input oferta.json --output saida\oferta.mp4 --foto produto.jpg --piper-exe C:\Piper\piper.exe --piper-modelo C:\Piper\vozes\modelo.onnx

A escolha e instalação do modelo Piper não são automatizadas nesta versão. A integração do Windows e Piper precisa ser verificada na máquina do usuário.

## Controle de qualidade

- Storyboard ajustado à duração da narração (limite de 28 s para a voz).
- Narração normalizada, trilha baixa e fade no final, limitador contra picos.
- Vídeo 1080 × 1920 em H.264 com áudio AAC; saída conferida com FFprobe.
- O arquivo final só substitui o destino após validação do vídeo e áudio.
- Utilize imagem real e material de uso autorizado. Nenhuma música precisa ser embutida; sem trilha, somente voz.
- A etapa atual reutiliza quatro cenas com movimento independente do produto e aceita filmagem real nas duas primeiras. Variedade de layouts, efeitos multicamada, animação de texto e legendas sincronizadas são evoluções separadas, guiada pelos dados de desempenho das próprias contas.

Considere uma tarefa do Windows apenas depois de validar a saída com ofertas reais. Não rode a rotina de publicação durante testes.

## Diagnóstico do computador antes de homologar

Com o ambiente virtual instalado, abra o PowerShell na pasta do projeto:

    .\.venv-ratec\Scripts\python.exe ratec_local_check.py --modo tom

O diagnóstico gera uma imagem sintética e um tom de teste, renderiza e mistura o MP4
e verifica resolução 1080 × 1920, 30 FPS, H.264/AAC e decodificação integral.
O arquivo temporário é removido ao final; o relatório JSON não contém caminhos
privados, dados de ofertas, tokens ou informações de contas. Código de saída 0
indica sucesso; 2 indica que a homologação local ainda não passou.

O teste com tom **não** homologa narração em português. Para validar uma voz SAPI
portuguesa já instalada no próprio Windows:

    .\.venv-ratec\Scripts\python.exe ratec_local_check.py --modo sapi

Para validar uma instalação Piper existente, use `--modo piper --piper-exe caminho-do-executavel --piper-modelo caminho-do-modelo.onnx`. Verifique a licença e o idioma do modelo antes de testar. O diagnóstico não instala vozes nem serviços.

Nenhum desses comandos agenda ou publica vídeos.

## Aplicativo Windows de teste

O arquivo `ratec_desktop.py` oferece um formulário de oferta com imagem local,
clipe, preço atual/anterior, estilo, gancho, texto de narração e trilha opcional.
O desconto é calculado a partir dos preços. É possível gerar uma demonstração
sintética, claramente identificada como **não publicar**. O programa não usa
contas, APIs de publicação ou serviços pagos. Valida o arquivo final com FFprobe
e decodificação integral, e abre o resultado no player do Windows.

O pacote de teste usa a instalação do RATEC na própria máquina, não é um
instalador autônomo para outro PC. Mantenha `saida/RATEC-Teste.exe` ao lado
da pasta `ratec-runtime` e da cópia do projeto. Requer:

- `.venv-ratec/Scripts/python.exe`, Pillow, PyInstaller e Piper TTS para voz local;
- `saida/ratec-runtime/ffmpeg/ffmpeg.exe` e `ffprobe.exe`;
- modelo e configuração `pt_BR-faber-medium.onnx` na pasta
  `saida/ratec-runtime/vozes/`; obtenha do repositório oficial Piper Voices e
  preserve o cartão do modelo. Alternativamente use sua própria voz gravada.

Compile com `tools/build_ratec_desktop.ps1` e use `-SelfTest` para um MP4
de demonstração e relatório em `saida/ratec-desktop-smoke.json`.
O executável roda um único render RATEC por vez, com prioridade inferior,
sem GPU obrigatória. Aguarde o Studio Passivo estar ocioso antes de renderizar.
