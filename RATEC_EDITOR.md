# RATEC AI HUB — Editor audiovisual local

O editor novo é independente dos geradores atuais. Não substitui os scripts existentes e não é chamado pelos workflows de publicação.

## Recursos
- Vídeo vertical 1080 × 1920, 30 FPS, H.264/AAC.
- Quatro cenas: apresentação, produto e preço, informações para compra consciente e chamada para ação.
- Três ritmos selecionáveis: `standard` (equilibrado), `impact` (mais rápido e energético) e `calm` (mais pausado), com durações, zoom e transições próprios.
- Fundos em camadas, identidade visual RATEC, tipografia Inter já presente no repositório e movimento de zoom e transições suaves entre as cenas.
- Imagem de produto com limite de tamanho, validação de HTTPS público, bloqueio de endereços locais/privados, redirecionamentos revalidados e fallback visual quando a URL falha.
- Trilha opcional fornecida localmente. Sem trilha, gera áudio silencioso.
- Não publica, não envia mensagens, não altera estado.json nem CSVs e não faz commit.
- Sem APIs de IA, assinaturas ou serviços pagos.

## Dependências
Python 3.10+, Pillow e FFmpeg. Como alternativa ao FFmpeg do sistema, instale imageio-ffmpeg.

## Exemplo de entrada
Crie oferta.json com os campos abaixo:

    {
      "title": "Headset gamer sem fio com Bluetooth",
      "price": "149,90",
      "old_price": "229,90",
      "discount": "35",
      "store": "Shopee",
      "image_url": "https://exemplo.com/imagem.jpg",
      "cta": "O link está no grupo. Confira as condições!"
    }

Gere o vídeo:

    python ratec_editor.py --input oferta.json --output saida/oferta_ratec.mp4

# Versão rápida ou mais pausada
python ratec_editor.py --input oferta.json --output saida/oferta_impact.mp4 --style impact
python ratec_editor.py --input oferta.json --output saida/oferta_calm.mp4 --style calm

Trilha opcional, somente se você tiver direito de uso:

    python ratec_editor.py --input oferta.json --output saida/oferta_ratec.mp4 --music midia/trilha.m4a

## Testes

    python -m unittest discover -s tests -v

## Integração futura
A ferramenta deve ser comparada com os vídeos atuais e validada em diferentes produtos antes de integrar com TikTok, Instagram, Telegram ou WhatsApp. Renderizar nunca deve publicar automaticamente.
