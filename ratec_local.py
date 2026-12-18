"""Operário local RATEC: produto + narração + trilha opcional, sem publicar ou usar IA paga."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from ratec_editor import render_offer, money


def _executar(args, timeout=120, **kw):
    try:
        return subprocess.run([str(x) for x in args], check=True, capture_output=True,
                              timeout=timeout, **kw)
    except subprocess.CalledProcessError as exc:
        # Não incluir parâmetros, caminhos privados ou texto de narração nos logs.
        raise RuntimeError(f"Ferramenta local falhou (código {exc.returncode}). Verifique a instalação.") from exc


def ferramentas():
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("Instale FFmpeg completo (ffmpeg e ffprobe) e adicione ao PATH.")
    return ffmpeg, ffprobe


def roteiro(data):
    titulo = " ".join(str(data.get("title") or data.get("titulo") or "").split())
    preco = money(data.get("price", data.get("preco", data.get("preco_por"))))
    if not titulo or not preco:
        raise ValueError("Informe título e preço válido.")
    titulo = titulo[:100].rsplit(" ", 1)[0] if len(titulo) > 100 else titulo
    reais, centavos = preco.removeprefix("R$ ").split(",")
    preco_falado = reais.replace(".", "") + " reais"
    if centavos != "00":
        preco_falado += " e " + str(int(centavos)) + " centavos"
    return f"Achado do dia! {titulo}, por {preco_falado}. Confira o link no grupo Ratec Promos."


def narrar(texto, destino, *, voz=None, piper=None, modelo=None):
    destino = Path(destino)
    if piper or modelo:
        if not piper or not modelo:
            raise ValueError("Informe o executável e o modelo Piper juntos.")
        piper, modelo = Path(piper).resolve(), Path(modelo).resolve()
        if not piper.is_file() or not modelo.is_file() or not Path(str(modelo) + ".json").is_file():
            raise ValueError("Piper ou seus arquivos de voz .onnx e .onnx.json não encontrados.")
        _executar([piper, "-m", modelo, "-f", destino, "--", texto], 120)
    elif os.name == "nt":
        script = Path(__file__).resolve().parent / "tools" / "narrar_windows.ps1"
        texto_path = destino.with_suffix(".txt")
        texto_path.write_text(texto, encoding="utf-8")
        cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", script,
               "-TextoArquivo", texto_path, "-Saida", destino]
        if voz:
            cmd += ["-Voz", voz]
        _executar(cmd, 120)
    else:
        raise RuntimeError("Use uma gravação local, um modelo Piper licenciado ou uma voz portuguesa do Windows.")
    if not destino.is_file() or destino.stat().st_size < 100:
        raise RuntimeError("A voz local não gerou um arquivo de áudio válido.")
    return destino


def inspecionar(ffprobe, path):
    result = _executar([ffprobe, "-v", "error", "-show_streams", "-show_format",
                       "-of", "json", path], 30)
    info = json.loads(result.stdout)
    duracao = float(info.get("format", {}).get("duration", 0))
    if not math.isfinite(duracao) or duracao <= 0:
        raise ValueError("Arquivo de mídia sem duração válida.")
    return duracao, info.get("streams", [])


def mixar(ffmpeg, ffprobe, video, voz, trilha, destino):
    duracao, video_streams = inspecionar(ffprobe, video)
    voz_dur, voz_streams = inspecionar(ffprobe, voz)
    if not any(s.get("codec_type") == "audio" for s in voz_streams):
        raise ValueError("A narração não contém áudio.")
    if not any(s.get("codec_type") == "video" for s in video_streams):
        raise ValueError("O vídeo não contém imagens.")
    if voz_dur + 0.3 > duracao + 0.05:
        raise ValueError("Narração maior que o vídeo; reduza o roteiro.")
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-i", voz]
    voz_filtro = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
                  f"loudnorm=I=-16:TP=-1.5:LRA=7,adelay=150:all=1,"
                  f"apad,atrim=duration={duracao:.3f}[nar]")
    if trilha:
        trilha = Path(trilha)
        _, audio_streams = inspecionar(ffprobe, trilha)
        if not any(s.get("codec_type") == "audio" for s in audio_streams):
            raise ValueError("A trilha selecionada não contém áudio.")
        cmd += ["-stream_loop", "-1", "-i", trilha]
        # Trilha discreta, voz normalizada e limitador final evitam música sobre a locução.
        filtros = (voz_filtro + f";[2:a]aresample=48000,aformat=channel_layouts=stereo,"
                   f"volume=0.12,atrim=duration={duracao:.3f},afade=t=in:d=0.25,"
                   f"afade=t=out:st={max(0, duracao-0.6):.3f}:d=0.6[bg];"
                   "[nar][bg]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.93[a]")
    else:
        filtros = voz_filtro + ";[nar]alimiter=limit=0.93[a]"
    cmd += ["-filter_complex", filtros, "-map", "0:v:0", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-t", f"{duracao:.3f}", "-movflags", "+faststart", destino]
    _executar(cmd, 120)
    _, streams = inspecionar(ffprobe, destino)
    if not any(s.get("codec_type") == "audio" for s in streams) or not any(
        s.get("codec_type") == "video" and s.get("width") == 1080 and s.get("height") == 1920 for s in streams
    ):
        raise RuntimeError("Controle de qualidade: o MP4 final não tem vídeo 1080x1920 e áudio.")
    return Path(destino)


def produzir(data, output, *, photo=None, footage=None, music=None, style="calm", voice=None,
             piper=None, model=None, windows_voice=None):
    ffmpeg, ffprobe = ferramentas()
    output = Path(output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() != ".mp4":
        raise ValueError("Escolha um destino .mp4.")
    if any(output == Path(source).expanduser().resolve() for source in (photo, footage, music, voice) if source):
        raise ValueError("O vídeo de saída não pode sobrescrever um arquivo de origem.")
    if footage:
        _, footage_streams = inspecionar(ffprobe, footage)
        if not any(s.get("codec_type") == "video" for s in footage_streams):
            raise ValueError("O clipe local não contém vídeo.")
    with tempfile.TemporaryDirectory(prefix="ratec-local-", dir=output.parent) as tmp:
        dir_tmp = Path(tmp)
        if voice:
            wav = Path(voice).expanduser().resolve()
        else:
            texto = str(data.get("narration") or roteiro(data))
            if len(texto) > 350:
                raise ValueError("Roteiro muito longo; limite de 350 caracteres.")
            wav = narrar(texto, dir_tmp / "voz.wav",
                         voz=windows_voice, piper=piper, modelo=model)
        tempo, streams = inspecionar(ffprobe, wav)
        if not any(s.get("codec_type") == "audio" for s in streams):
            raise ValueError("Arquivo de voz sem áudio.")
        if tempo > 28:
            raise ValueError("Locução acima de 28 segundos. Use um roteiro curto.")
        video = render_offer(data, dir_tmp / "video.mp4", style=style, photo_path=photo,
                             min_duration=tempo + 0.8, footage_path=footage)
        final = mixar(ffmpeg, ffprobe, video, wav, music, dir_tmp / "final.mp4")
        os.replace(final, output)
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--foto", type=Path, help="Imagem local do produto")
    p.add_argument("--clipe", type=Path, help="Filmagem local do produto para as duas primeiras cenas")
    p.add_argument("--trilha", type=Path, help="Trilha local licenciada (opcional)")
    p.add_argument("--voz", type=Path, help="Narração pré-gravada (WAV ou MP3)")
    p.add_argument("--voz-windows", help="Nome de uma voz portuguesa do Windows")
    p.add_argument("--piper-exe", type=Path)
    p.add_argument("--piper-modelo", type=Path)
    p.add_argument("--style", choices=["standard", "impact", "calm"], default="calm")
    args = p.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Entrada precisa ser um objeto JSON.")
        path = produzir(data, args.output, photo=args.foto, footage=args.clipe, music=args.trilha, style=args.style,
                        voice=args.voz, piper=args.piper_exe, model=args.piper_modelo,
                        windows_voice=args.voz_windows)
        print("Vídeo local criado:", path)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        p.exit(2, f"Erro: {exc}\n")


if __name__ == "__main__":
    main()
