"""Diagnóstico de ponta a ponta do worker RATEC, sem rede, contas ou publicação.

O teste usa exclusivamente uma imagem sintética e áudio de teste local.
Por padrão, usa um tom, não uma voz. Em Windows, --modo sapi testa locução
portuguesa real instalada; --modo piper aceita um modelo local autorizado.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile

def verificar_video(duracao, streams):
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    try:
        fps = Fraction(video.get("avg_frame_rate", "0"))
    except (ValueError, ZeroDivisionError, TypeError):
        fps = 0
    if not (video.get("codec_name") == "h264" and video.get("width") == 1080
            and video.get("height") == 1920 and fps == 30
            and audio.get("codec_name") == "aac" and 0 < duracao <= 30):
        raise ValueError("formato_final_invalido")
    return {"resolucao": "1080x1920", "fps": 30, "video": "h264",
            "audio": "aac", "duracao_segundos": round(duracao, 2)}


def diagnostico(modo="tom", voz_windows=None, piper=None, modelo=None):
    from PIL import Image, ImageDraw
    from ratec_local import ferramentas, inspecionar, produzir

    if modo not in {"tom", "sapi", "piper"}:
        raise ValueError("modo_invalido")
    if modo == "sapi" and os.name != "nt":
        raise ValueError("sapi_requer_windows")
    if modo == "piper" and not (piper and modelo):
        raise ValueError("piper_requer_executavel_e_modelo_local")

    ffmpeg, ffprobe = ferramentas()
    with tempfile.TemporaryDirectory(prefix="ratec-diagnostico-") as tmp:
        work = Path(tmp)
        foto, voz, saida = (work / name for name in ("teste.png", "teste.wav", "teste.mp4"))
        img = Image.new("RGB", (900, 900), (12, 25, 48))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((140, 180, 760, 720), radius=55, fill=(54, 220, 255))
        draw.rectangle((200, 250, 700, 650), fill=(12, 25, 48))
        draw.line((250, 450, 400, 580, 650, 320), fill=(67, 235, 151), width=30)
        img.save(foto)
        data = {"title": "TESTE LOCAL - NAO PUBLICAR", "price": 1.0,
                "store": "SIMULACAO", "cta": "DIAGNOSTICO - NAO PUBLICAR",
                "narration": "Este é um teste local do editor Ratec. Não é uma oferta real."}
        options = {"photo": foto, "style": "impact"}
        if modo == "tom":
            subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                            "sine=frequency=440:duration=1", str(voz)],
                           check=True, capture_output=True, timeout=30)
            options["voice"] = voz
        elif modo == "sapi":
            options["windows_voice"] = voz_windows
        else:
            options.update(piper=piper, model=modelo)

        produzir(data, saida, **options)
        duracao, streams = inspecionar(ffprobe, saida)
        report = verificar_video(duracao, streams)
        # Decodifica integralmente ambos os fluxos. FFprobe sozinho não detecta
        # todos os erros de quadros ou pacotes de um arquivo que parece válido.
        subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", str(saida),
                        "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"],
                       check=True, capture_output=True, timeout=120)
        report.update(status="aprovado", sistema=platform.system(), modo=modo,
                      voz_portuguesa_testada=modo == "sapi",
                      piper_testado=modo == "piper", publicacao=False,
                      decodificacao_integral=True, tamanho_bytes=saida.stat().st_size)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modo", choices=("tom", "sapi", "piper"), default="tom")
    parser.add_argument("--voz-windows")
    parser.add_argument("--piper-exe", type=Path)
    parser.add_argument("--piper-modelo", type=Path)
    args = parser.parse_args()
    try:
        result = diagnostico(args.modo, args.voz_windows, args.piper_exe, args.piper_modelo)
    except ImportError:
        result = {"status": "falhou", "erro": "dependencia_python_ausente"}
    except ValueError as exc:
        # Erros de mídia de bibliotecas podem incluir caminhos; não os divulgue.
        known = {"modo_invalido", "formato_final_invalido", "sapi_requer_windows",
                 "piper_requer_executavel_e_modelo_local"}
        result = {"status": "falhou", "erro": str(exc) if str(exc) in known else "dados_invalidos"}
    except (OSError, RuntimeError, subprocess.SubprocessError):
        result = {"status": "falhou", "erro": "ferramenta_ou_renderizacao_local_falhou"}
    result.setdefault("sistema", platform.system())
    result.setdefault("modo", args.modo)
    result.setdefault("publicacao", False)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0 if result["status"] == "aprovado" else 2


if __name__ == "__main__":
    raise SystemExit(main())
