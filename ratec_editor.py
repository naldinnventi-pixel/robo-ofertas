"""Editor audiovisual local do RATEC AI HUB. Renderiza, mas nunca publica nem altera estado."""
from __future__ import annotations
import argparse, io, ipaddress, json, math, os, re, shutil, socket, subprocess, tempfile, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS = 1080, 1920, 30
MAX_IMAGE_BYTES = 12 * 1024 * 1024
C = {"bg": (8, 13, 27), "panel": (18, 28, 49), "cyan": (54, 220, 255),
     "green": (67, 235, 151), "white": (248, 250, 255), "muted": (161, 177, 202),
     "yellow": (255, 218, 91)}


def money(value: Any) -> str:
    if value is None or value == "":
        return ""
    try:
        if isinstance(value, (int, float)):
            number = float(value)
        else:
            raw = str(value).strip().replace("R$", "").replace(" ", "")
            if "," in raw:
                raw = raw.replace(".", "").replace(",", ".")
            number = float(raw)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number) or number < 0:
        return ""
    return "R$ " + f"{number:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def font(size: int, weight: str = "bold"):
    names = {"black": "Inter-Black.otf", "bold": "Inter-Bold.otf", "extra": "Inter-ExtraBold.otf",
             "medium": "Inter-Medium.otf", "semi": "Inter-SemiBold.otf"}
    path = Path(__file__).resolve().parent / "midia" / "fontes" / names.get(weight, names["bold"])
    for candidate in (str(path), "DejaVuSans-Bold.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            pass
    return ImageFont.load_default()


def _wrap(draw, text, fnt, max_width, max_lines=3):
    def width(value):
        box = draw.textbbox((0, 0), value, font=fnt)
        return max(box[2], box[2] - box[0])
    lines, current = [], ""
    for word in str(text or "").replace("\n", " ").split():
        candidate = (current + " " + word).strip()
        if width(candidate) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        while word and width(word) > max_width:
            # Um SKU ou palavra sem espaços também precisa caber na linha.
            low, high = 0, len(word)
            while low < high:
                mid = (low + high + 1) // 2
                if width(word[:mid]) <= max_width:
                    low = mid
                else:
                    high = mid - 1
            if not low:
                lines.append("…" if width("…") <= max_width else "")
                word = word[1:]
            else:
                lines.append(word[:low])
                word = word[low:]
            if len(lines) > max_lines:
                break
        if len(lines) > max_lines:
            break
        current = word
    if current and len(lines) <= max_lines:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and width(last + "…") > max_width:
            last = last[:-1]
        lines[-1] = last.rstrip() + ("…" if width("…") <= max_width else "")
    return lines


def _center(draw, text, y, size, fill, weight="bold", max_width=920, max_lines=2, stroke=0):
    fnt = font(size, weight)
    lines = _wrap(draw, text, fnt, max_width, max_lines)
    for i, line in enumerate(lines):
        box = draw.textbbox((0, 0), line, font=fnt, stroke_width=stroke)
        x = (W - (box[2] - box[0])) // 2 - box[0]
        draw.text((x, y + i * int(size * 1.22)), line, font=fnt, fill=fill,
                  stroke_width=stroke, stroke_fill=(0, 0, 0))
    return y + len(lines) * int(size * 1.22)


def _pill(draw, text, y, fill, fg=C["bg"], size=36):
    fnt = font(size, "extra")
    box = draw.textbbox((0, 0), text, font=fnt)
    width, height = box[2] - box[0], box[3] - box[1]
    x = (W - width) // 2 - 30
    draw.rounded_rectangle((x, y, x + width + 60, y + height + 34), radius=22, fill=fill)
    draw.text((x + 30 - box[0], y + 17 - box[1]), text, font=fnt, fill=fg)


def _background(accent=C["cyan"]):
    mask = Image.linear_gradient("L").resize((W, H))
    img = ImageOps.colorize(mask, black=(7, 12, 25), white=(19, 34, 62)).convert("RGBA")
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(glow)
    d.ellipse((W - 520, 100, W + 220, 850), fill=(*accent, 65))
    d.ellipse((-420, 1120, 360, 1900), fill=(*C["green"], 25))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(115)))
    # Desenhar linhas em camada transparente e compor de verdade: converter RGBA
    # direto para RGB descartava o alfa e deixava a grade quase branca.
    grid = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(grid)
    for y in range(100, H, 110):
        d.line((0, y, W, y), fill=(255, 255, 255, 12), width=1)
    for x in range(50, W, 110):
        d.line((x, 0, x, H), fill=(255, 255, 255, 10), width=1)
    img.alpha_composite(grid)
    d = ImageDraw.Draw(img)
    d.text((70, 52), "RATEC PROMOS", font=font(32, "black"), fill=C["white"])
    d.rounded_rectangle((70, 105, 300, 115), radius=5, fill=accent)
    return img.convert("RGB")


def _validate_image_url(url):
    """Aceita apenas HTTPS público; bloqueia destinos locais e redes privadas."""
    try:
        parsed = urllib.parse.urlsplit(str(url))
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        if parsed.port not in (None, 443):
            return False
        host = parsed.hostname.encode("idna").decode("ascii")
        addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        return bool(addresses) and all(ipaddress.ip_address(addr.split("%")[0]).is_global for addr in addresses)
    except (ValueError, OSError, UnicodeError):
        return False


class _SafeImageRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _validate_image_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirecionamento para destino não permitido", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(url):
    if not _validate_image_url(url):
        return None
    try:
        req = urllib.request.Request(str(url), headers={"User-Agent": "RATEC-AI-HUB/1.0"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SafeImageRedirect())
        with opener.open(req, timeout=20) as response:
            if response.headers.get_content_type() not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
                return None
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_IMAGE_BYTES:
                return None
            raw = response.read(MAX_IMAGE_BYTES + 1)
        if len(raw) > MAX_IMAGE_BYTES:
            return None
        with Image.open(io.BytesIO(raw)) as im:
            im.verify()
        with Image.open(io.BytesIO(raw)) as im:
            result = ImageOps.exif_transpose(im).convert("RGB")
            result.thumbnail((820, 760), Image.Resampling.LANCZOS)
            return result.copy()
    except Exception:
        # Não registrar URL, query string nem resposta remota nos logs.
        print("[RATEC editor] imagem indisponível ou bloqueada.")
        return None


def _local_photo(path):
    """Leitura explícita de um arquivo local escolhido pelo operador do renderizador."""
    path = Path(path).expanduser().resolve()
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("Imagem local ausente ou maior que 12 MB.")
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            result = ImageOps.exif_transpose(im).convert("RGB")
            result.thumbnail((820, 760), Image.Resampling.LANCZOS)
            return result.copy()
    except (OSError, ValueError) as exc:
        raise ValueError("Imagem local inválida.") from exc


def _product_card(photo):
    card = Image.new("RGB", (900, 820), (248, 250, 253))
    if photo is None:
        d = ImageDraw.Draw(card)
        d.rounded_rectangle((250, 180, 650, 590), radius=60, fill=(224, 232, 245))
        d.ellipse((355, 275, 545, 465), fill=C["cyan"])
        d.text((450, 680), "OFERTA", font=font(48, "black"), fill=(20, 32, 52), anchor="mm")
    else:
        fitted = ImageOps.contain(photo, (820, 760), method=Image.Resampling.LANCZOS)
        card.paste(fitted, ((900 - fitted.width) // 2, (820 - fitted.height) // 2))
    return card


HOOKS = ("product", "price", "saving")
INTRO_CARD = (90, 670, 900, 820)
PRICE_CARD = (90, 500, 900, 820)


def _intro(title, store, photo, *, hook="product", price="", discount=""):
    # Aberturas diferentes, sem inventar escassez ou benefícios.
    accent = C["cyan"] if hook == "product" else C["green"] if hook == "price" else C["yellow"]
    img = _background(accent)
    d = ImageDraw.Draw(img)
    if hook == "price":
        _pill(d, "PREÇO DA OFERTA", 180, accent)
        _center(d, price, 295, 100, accent, "black", 930, 1, 2)
        _center(d, title, 440, 58, C["white"], "bold", 920, 2)
    elif hook == "saving" and discount:
        _pill(d, "ECONOMIA SOBRE O PREÇO DE REFERÊNCIA", 180, accent, size=27)
        _center(d, f"{discount}% OFF", 295, 108, accent, "black", 930, 1, 2)
        _center(d, title, 440, 58, C["white"], "bold", 920, 2)
    else:
        _pill(d, "ACHADO DO DIA", 180, accent)
        _center(d, title, 315, 72, C["white"], "black", 930, 3, 2)
    x,y,w,h = INTRO_CARD
    img.paste(_product_card(photo), (x,y))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((x-10,y-10,x+w+10,y+h+10), radius=25, outline=accent, width=5)
    _center(d, f"OFERTA NA {store}".strip().upper(), 1530, 36, C["muted"], "bold", 900, 1)
    return img


def _price_scene(title, price, old, discount, photo):
    img = _background(C["green"])
    d = ImageDraw.Draw(img)
    _pill(d, "CONFIRA O PREÇO", 160, C["green"])
    _center(d, title, 285, 58, C["white"], "black", 920, 2, 2)
    img.paste(_product_card(photo), PRICE_CARD[:2])
    d = ImageDraw.Draw(img)
    if old:
        label = f"DE {old}"
        _center(d, label, 1340, 48, C["muted"], "bold", 900, 1)
        f = font(48, "bold")
        width = d.textbbox((0, 0), label, font=f)[2]
        d.line(((W-width)//2, 1370, (W+width)//2, 1370), fill=(255, 93, 105), width=8)
    _center(d, f"POR {price}", 1410, 94, C["yellow"], "black", 1000, 1, 3)
    if discount:
        _pill(d, f"{discount}% OFF", 1540, (255, 93, 105), C["white"], 42)
    return img


def _value_scene(title, discount, store):
    img = _background((155, 118, 255))
    d = ImageDraw.Draw(img)
    _pill(d, "VALE CONFERIR", 250, (155, 118, 255), C["white"])
    _center(d, title, 510, 74, C["white"], "black", 900, 3, 2)
    d.rounded_rectangle((100, 1010, 980, 1450), radius=36, fill=C["panel"], outline=(76, 92, 130), width=3)
    if discount:
        _center(d, f"{discount}% OFF", 1080, 108, C["green"], "black", 820, 1, 2)
        _center(d, f"Oferta na {store}", 1250, 46, C["white"], "semi", 790, 2)
    else:
        _center(d, f"Oferta na {store}", 1110, 64, C["white"], "black", 790, 2)
    _center(d, "Confira preço e disponibilidade", 1540, 42, C["muted"], "semi", 900, 2)
    return img


def _cta_scene(store, cta):
    img = _background(C["green"])
    d = ImageDraw.Draw(img)
    _pill(d, "CURTIU O ACHADO?", 280, C["green"])
    _center(d, cta, 570, 88, C["white"], "black", 900, 3, 2)
    d.rounded_rectangle((100, 1100, 980, 1320), radius=42, fill=C["panel"], outline=C["green"], width=4)
    _center(d, "VER OFERTA NO GRUPO", 1170, 50, C["green"], "black", 820, 2)
    _center(d, "Siga a RATEC PROMOS para mais achados", 1500, 38, C["muted"], "bold", 900, 1)
    _center(d, "OFERTAS • TECNOLOGIA • OPORTUNIDADES", 1580, 28, C["white"], "medium", 1000, 1)
    return img


def _ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as exc:
        raise RuntimeError("FFmpeg não encontrado. Instale FFmpeg ou imageio-ffmpeg.") from exc


def _clip(ffmpeg, image_path, clip_path, seconds, zoom, *, card_region=None, footage=None):
    frames = max(1, round(seconds * FPS))
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1",
           "-framerate", str(FPS), "-i", str(image_path)]
    if card_region:
        # Textos e logotipo permanecem legíveis; apenas a mídia do produto se move.
        x, y, cw, ch = card_region
        if footage:
            cmd += ["-stream_loop", "-1", "-i", str(footage)]
            filters = (f"[0:v]fps={FPS},setsar=1[base];"
                       f"[1:v]fps={FPS},scale={cw}:{ch}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                       f"pad={cw}:{ch}:(ow-iw)/2:(oh-ih)/2:color=0xF8FAFD,setsar=1[media];"
                       f"[base][media]overlay={x}:{y}:shortest=1,format=yuv420p[out]")
        else:
            zoom_card = min(zoom, 1.055)
            step = (zoom_card - 1) / frames
            filters = (f"[0:v]split[base][source];[source]crop={cw}:{ch}:{x}:{y},"
                       f"zoompan=z='min(zoom+{step:.8f},{zoom_card:.4f})':"
                       f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={cw}x{ch}:fps={FPS},setsar=1[media];"
                       f"[base][media]overlay={x}:{y}:shortest=1,format=yuv420p[out]")
        cmd += ["-filter_complex", filters, "-map", "[out]"]
    else:
        # Nas demais cenas, não aproximar a tela a ponto de recortar textos/CTA.
        safe_zoom = min(zoom, 1.035)
        step = (safe_zoom - 1) / frames
        vf = (f"zoompan=z='min(zoom+{step:.8f},{safe_zoom:.4f})':"
              f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
              f"d={frames}:s={W}x{H}:fps={FPS},format=yuv420p")
        cmd += ["-vf", vf]
    cmd += ["-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "19", "-pix_fmt", "yuv420p", str(clip_path)]
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=240)


STYLE_PRESETS = {
    "standard": {"durations": (2.8, 3.0, 2.6, 2.6), "zooms": (1.055, 1.075, 1.045, 1.05),
                 "transition": 0.35, "effects": ("fade", "smoothleft", "fadeblack")},
    "impact": {"durations": (2.0, 2.4, 1.9, 2.0), "zooms": (1.09, 1.12, 1.07, 1.08),
               "transition": 0.22, "effects": ("wipeleft", "zoomin", "fade")},
    "calm": {"durations": (3.5, 3.8, 3.2, 3.0), "zooms": (1.035, 1.045, 1.03, 1.035),
             "transition": 0.5, "effects": ("fade", "smoothleft", "fadeblack")},
}


def render_offer(data: dict[str, Any], output: str | Path, music: str | Path | None = None,
                 style: str | None = None, *, photo_path: str | Path | None = None,
                 min_duration: float | None = None, footage_path: str | Path | None = None) -> Path:
    if not isinstance(data, dict):
        raise TypeError("A entrada precisa ser um objeto JSON.")
    title = str(data.get("title") or data.get("titulo") or "").strip()
    price = money(data.get("price", data.get("preco", data.get("preco_por"))))
    if not title:
        raise ValueError("Informe title/titulo no JSON.")
    if not price:
        raise ValueError("Informe um preço válido em price/preco_por.")
    old = money(data.get("old_price", data.get("preco_de")))
    raw_discount = str(data.get("discount") or data.get("desconto") or "").strip()
    valid_discount = re.fullmatch(r"([1-9][0-9]?)\s*%?", raw_discount)
    discount = valid_discount.group(1) if valid_discount else ""
    store = str(data.get("store") or data.get("loja") or "loja parceira").strip()
    cta = str(data.get("cta") or "O link está no grupo. Confira as condições!")
    selected_style = style or str(data.get("style") or "standard").strip().lower()
    if selected_style not in STYLE_PRESETS:
        raise ValueError(f"Estilo inválido: {selected_style}. Use standard, impact ou calm.")
    hook = str(data.get("hook") or "product").strip().lower()
    if hook not in HOOKS:
        raise ValueError("Gancho inválido. Use product, price ou saving.")
    if hook == "saving" and not discount:
        hook = "price"
    preset = STYLE_PRESETS[selected_style]
    footage = Path(footage_path).expanduser().resolve() if footage_path else None
    if footage and not footage.is_file():
        raise ValueError("Clipe local não encontrado.")
    photo = _local_photo(photo_path) if photo_path else _download(data.get("image_url") or data.get("imagem_url") or data.get("imagem"))
    durations = preset["durations"]
    if min_duration is not None:
        if not math.isfinite(min_duration) or not 0 < min_duration <= 30:
            raise ValueError("Duração mínima deve estar entre 0 e 30 segundos.")
        needed = min_duration + preset["transition"] * 3
        if sum(durations) < needed:
            scale = needed / sum(durations)
            durations = tuple(math.ceil(d * scale * FPS) / FPS for d in durations)
    scenes = [(_intro(title, store, photo, hook=hook, price=price, discount=discount), durations[0], preset["zooms"][0]),
              (_price_scene(title, price, old, discount, photo), durations[1], preset["zooms"][1]),
              (_value_scene(title, discount, store), durations[2], preset["zooms"][2]),
              (_cta_scene(store, cta), durations[3], preset["zooms"][3])]
    target = Path(output).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg()
    with tempfile.TemporaryDirectory(prefix="ratec-editor-") as tmp:
        work = Path(tmp)
        clips = []
        for i, (scene, seconds, zoom) in enumerate(scenes):
            png, mp4 = work / f"scene_{i}.png", work / f"clip_{i}.mp4"
            scene.save(png, format="PNG", optimize=True)
            card = (INTRO_CARD, PRICE_CARD)[i] if i < 2 else None
            _clip(ffmpeg, png, mp4, seconds, zoom, card_region=card, footage=footage if card else None)
            clips.append(mp4)
        temp_output = work / "final.mp4"
        transition = preset["transition"]
        total = sum(item[1] for item in scenes) - transition * (len(clips) - 1)
        # FFmpeg 7.x: setpts antes de fps preserva a taxa constante exigida por xfade.
        filters = [f"[{i}:v]setpts=PTS-STARTPTS,fps={FPS},settb=AVTB[v{i}]" for i in range(len(clips))]
        previous = "[v0]"
        elapsed = scenes[0][1]
        transition_types = preset["effects"]
        for i in range(1, len(clips)):
            offset = elapsed - transition
            label = f"[x{i}]"
            effect = transition_types[(i - 1) % len(transition_types)]
            filters.append(
                f"{previous}[v{i}]xfade=transition={effect}:duration={transition:.2f}:offset={offset:.2f},fps={FPS},settb=AVTB{label}"
            )
            previous = label
            elapsed += scenes[i][1] - transition
        filters.append(f"{previous}format=yuv420p[vout]")
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        for clip in clips:
            cmd += ["-i", str(clip)]
        audio = Path(music).expanduser().resolve() if music else None
        audio_index = len(clips)
        if audio and audio.is_file():
            cmd += ["-stream_loop", "-1", "-i", str(audio)]
            filters.append(
                f"[{audio_index}:a]atrim=0:{total:.2f},afade=t=in:d=0.35,"
                f"afade=t=out:st={max(total-1.0, 0):.2f}:d=1,volume=0.72[aout]"
            )
        else:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
            filters.append(f"[{audio_index}:a]atrim=0:{total:.2f}[aout]")
        cmd += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]",
                "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                "-shortest", "-movflags", "+faststart", str(temp_output)]
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=600)
        if not temp_output.is_file() or temp_output.stat().st_size < 20_000:
            raise RuntimeError("O FFmpeg não gerou um MP4 válido.")
        shutil.copy2(temp_output, target)
    return target


def main():
    parser = argparse.ArgumentParser(description="RATEC AI HUB — editor de vídeos promocionais")
    parser.add_argument("--input", required=True, help="Arquivo JSON com os dados da oferta")
    parser.add_argument("--output", default="saida/ratec_oferta.mp4", help="Caminho do MP4 final")
    parser.add_argument("--music", help="Trilha local com licença confirmada (opcional)")
    parser.add_argument("--style", choices=tuple(STYLE_PRESETS), default="standard",
                        help="Ritmo: standard, impact (rápido) ou calm (mais pausado)")
    args = parser.parse_args()
    try:
        with open(args.input, "r", encoding="utf-8") as file:
            data = json.load(file)
        print("Vídeo criado:", render_offer(data, args.output, args.music, args.style))
    except (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"Erro ao gerar vídeo: {exc}\n")


if __name__ == "__main__":
    main()
