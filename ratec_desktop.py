"""Interface local de demonstração do RATEC. Não acessa contas nem publica."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import uuid

STYLES = {"Equilibrado": "standard", "Impacto": "impact", "Suave": "calm"}
HOOKS = {"Produto": "product", "Preço": "price", "Economia": "saving"}
DEMO_TEXT = "Este vídeo é uma demonstração local do editor Ratec. Nenhuma oferta real."


def project_root():
    # O executável de teste é instalado em saida/ na cópia local do projeto.
    return Path(sys.executable).resolve().parent.parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def parse_price(raw):
    text = str(raw).strip().replace("R$", "").replace(" ", "")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        value = Decimal(text)
        if not value.is_finite() or not Decimal("0.01") <= value <= Decimal("99999999.99"):
            raise ValueError
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ValueError("Informe um preço positivo válido.") from None


def payload(title, price, store, old_price="", narration="", cta="", hook="product"):
    title, store = title.strip(), store.strip()
    if not title or not store:
        raise ValueError("Preencha o produto e a loja.")
    if len(title) > 140 or len(store) > 65:
        raise ValueError("Use até 140 caracteres no produto e 65 na loja.")
    if hook not in HOOKS.values():
        raise ValueError("Gancho inválido.")
    value = parse_price(price)
    data = {"title": title, "price": str(value), "store": store,
            "cta": cta.strip()[:150] or "Confira as condições no grupo RATEC",
            "hook": hook}
    if str(old_price).strip():
        old = parse_price(old_price)
        if old <= value:
            raise ValueError("O preço anterior deve ser maior que o atual.")
        data["old_price"] = str(old)
        data["discount"] = str(max(0, int((old - value) * 100 / old)))
    if narration.strip():
        if len(narration.strip()) > 350:
            raise ValueError("A narração aceita até 350 caracteres.")
        data["narration"] = narration.strip()
    return data


def paths(root):
    root = Path(root).resolve()
    runtime = root / "saida" / "ratec-runtime"
    scripts = root / ".venv-ratec" / "Scripts"
    piper = next((scripts / name for name in ("piper.exe", "piper_tts.exe") if (scripts / name).is_file()), None)
    return {"python": scripts / "python.exe", "worker": root / "ratec_local.py",
            "ffmpeg": runtime / "ffmpeg" / "ffmpeg.exe", "ffprobe": runtime / "ffmpeg" / "ffprobe.exe",
            "piper": piper, "model": runtime / "vozes" / "pt_BR-faber-medium.onnx"}


def ensure_runtime(root, *, recorded=False):
    p = paths(root)
    required = ["python", "worker", "ffmpeg", "ffprobe"]
    if not recorded:
        required += ["piper", "model"]
    missing = [name for name in required if not p[name] or not p[name].is_file()]
    if not recorded and not Path(str(p["model"]) + ".json").is_file():
        missing.append("configuração da voz")
    if missing:
        raise RuntimeError("Ambiente de teste incompleto: " + ", ".join(missing))
    return p


def local_file(value, suffixes):
    if not value:
        return None
    file = Path(value).expanduser().resolve()
    if not file.is_file() or file.suffix.lower() not in suffixes:
        raise ValueError("Arquivo local inválido: " + file.name)
    return file


@contextmanager
def render_lock(folder):
    """Um render RATEC por vez, liberado até se o processo encerrar."""
    folder.mkdir(parents=True, exist_ok=True)
    file = (folder / ".ratec-desktop.lock").open("a+b")
    try:
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError("Já existe uma renderização RATEC ativa.") from None
        else:
            import fcntl
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("Já existe uma renderização RATEC ativa.") from None
        try:
            yield
        finally:
            file.seek(0)
            if os.name == "nt":
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(file, fcntl.LOCK_UN)
    finally:
        file.close()


def run(args, env, *, timeout=1200):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    result = subprocess.run([str(x) for x in args], env=env, text=True,
                            encoding="utf-8", errors="replace", capture_output=True,
                            timeout=timeout, creationflags=flags)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError("O processamento falhou: " + (detail[-1][:500] if detail else str(result.returncode)))
    return result.stdout


def demo_image(path):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1000, 1000), "#101A2F")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((210, 140, 790, 820), radius=62, fill="#243753", outline="#36DCFF", width=14)
    d.rounded_rectangle((275, 220, 725, 640), radius=36, fill="#101A2F")
    d.line((330, 450, 455, 560, 665, 300), fill="#43EB97", width=28, joint="curve")
    try:
        f = ImageFont.truetype("arial.ttf", 48)
    except OSError:
        f = ImageFont.load_default(size=44)
    d.text((500, 730), "PRODUTO SIMULADO", font=f, fill="white", anchor="mm")
    d.text((500, 900), "DEMO - NAO PUBLICAR", font=f, fill="#43EB97", anchor="mm")
    im.save(path)


def render(root, data, *, photo=None, footage=None, music=None, voice=None, style="calm", demo=False, output_dir=None):
    root = Path(root).resolve()
    if style not in STYLES.values():
        raise ValueError("Estilo inválido.")
    photo = local_file(photo, {".png", ".jpg", ".jpeg", ".webp"})
    footage = local_file(footage, {".mp4", ".mov", ".mkv", ".webm"})
    music = local_file(music, {".wav", ".mp3", ".m4a", ".aac", ".ogg"})
    voice = local_file(voice, {".wav", ".mp3", ".m4a", ".aac"})
    if not demo and not photo:
        raise ValueError("Selecione uma imagem local autorizada do produto.")
    p = ensure_runtime(root, recorded=bool(voice))
    env = os.environ.copy()
    env["PATH"] = str(p["ffmpeg"].parent) + os.pathsep + env.get("PATH", "")
    env["PYTHONUTF8"] = "1"
    output_dir = Path(output_dir).expanduser().resolve() if output_dir else root / "saida" / "teste-desktop"
    with render_lock(output_dir):
        name = ("DEMO-NAO-PUBLICAR" if demo else "RATEC-TESTE") + "-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        with tempfile.TemporaryDirectory(prefix="ratec-ui-", dir=output_dir) as work:
            work = Path(work)
            if demo:
                photo = work / "produto.png"
                demo_image(photo)
            input_json = work / "oferta.json"
            input_json.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temp_video = work / "video.mp4"
            args = [p["python"], p["worker"], "--input", input_json, "--output", temp_video,
                    "--foto", photo, "--style", style]
            if footage:
                args += ["--clipe", footage]
            if music:
                args += ["--trilha", music]
            if voice:
                args += ["--voz", voice]
            else:
                args += ["--piper-exe", p["piper"], "--piper-modelo", p["model"]]
            run(args, env)
            probe = json.loads(run([p["ffprobe"], "-v", "error", "-show_streams", "-show_format",
                                    "-of", "json", temp_video], env, timeout=30))
            video = next((s for s in probe["streams"] if s.get("codec_type") == "video"), {})
            audio = next((s for s in probe["streams"] if s.get("codec_type") == "audio"), {})
            duration = float(probe["format"]["duration"])
            if not (video.get("width") == 1080 and video.get("height") == 1920 and video.get("codec_name") == "h264"
                    and audio.get("codec_name") == "aac" and 0 < duration <= 30):
                raise RuntimeError("O vídeo não passou na validação técnica.")
            run([p["ffmpeg"], "-v", "error", "-xerror", "-i", temp_video,
                 "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], env, timeout=120)
            target = output_dir / (name + ".mp4")
            os.replace(temp_video, target)
        report = {"status": "aprovado", "arquivo": str(target), "duracao": round(duration, 2),
                  "resolucao": "1080x1920", "video": "h264", "audio": "aac",
                  "tamanho_bytes": target.stat().st_size, "decodificado": True,
                  "voz": "gravacao" if voice else "Piper pt-BR - Faber", "publicado": False}
        (output_dir / (name + ".json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report


def demo(root, output_dir=None):
    data = payload("Produto simulado", "149,90", "SIMULAÇÃO", "199,90",
                   DEMO_TEXT, "DEMONSTRAÇÃO — NÃO PUBLICAR", "saving")
    return render(root, data, style="impact", demo=True, output_dir=output_dir)


def self_test(root):
    path = root / "saida" / "ratec-desktop-smoke.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        report = demo(root)
    except Exception as exc:
        report = {"status": "falhou", "erro": str(exc)[:800], "publicado": False}
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["status"] == "aprovado" else 2


def gui(root):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    window = tk.Tk()
    window.title("RATEC AI HUB | Editor de teste")
    window.geometry("900x800")
    window.minsize(760, 730)
    window.configure(bg="#10182a")
    style = ttk.Style(window)
    style.theme_use("clam")
    style.configure("TFrame", background="#10182a")
    style.configure("TLabel", background="#10182a", foreground="#eff5ff", font=("Segoe UI", 10))
    style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground="#36dcff")
    style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=9)
    style.configure("Accent.TButton", background="#36dcff", foreground="#08111e", padding=10)
    style.map("Accent.TButton", background=[("disabled", "#526273"), ("active", "#43eb97")])
    style.configure("TEntry", fieldbackground="#e8eef8", foreground="#102034")
    style.configure("TCombobox", fieldbackground="#e8eef8", foreground="#102034")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    body.columnconfigure(1, weight=1)
    ttk.Label(body, text="RATEC AI HUB", style="Title.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(body, text="Editor local • Teste sem publicação • Use quando o Studio estiver ocioso").grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 16))
    vars = {}
    defaults = [("Produto", "title", ""), ("Preço atual (R$)", "price", ""), ("Preço anterior (opcional)", "old", ""),
                ("Loja", "store", ""), ("Chamada final", "cta", "Confira as condições no grupo RATEC")]
    row = 2
    for label, key, value in defaults:
        vars[key] = tk.StringVar(value=value)
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=5)
        ttk.Entry(body, textvariable=vars[key]).grid(row=row, column=1, columnspan=2, sticky="ew", pady=5)
        row += 1
    for label, key, choices in (("Estilo", "style", list(STYLES)), ("Gancho", "hook", list(HOOKS))):
        vars[key] = tk.StringVar(value=choices[0])
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Combobox(body, values=choices, textvariable=vars[key], state="readonly").grid(row=row, column=1, columnspan=2, sticky="ew", pady=5)
        row += 1
    for label, key, pattern in (("Imagem do produto", "photo", "*.png *.jpg *.jpeg *.webp"),
                                 ("Clipe (opcional)", "footage", "*.mp4 *.mov *.mkv *.webm"),
                                 ("Trilha licenciada (opcional)", "music", "*.wav *.mp3 *.m4a *.aac *.ogg"),
                                 ("Voz gravada (opcional)", "voice", "*.wav *.mp3 *.m4a *.aac")):
        var = vars[key] = tk.StringVar()
        ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", pady=5)
        ttk.Entry(body, textvariable=var).grid(row=row, column=1, sticky="ew", pady=5)
        def select(v=var, p=pattern):
            path = filedialog.askopenfilename(filetypes=[("Mídia local", p), ("Todos", "*.*")])
            if path:
                v.set(path)
        ttk.Button(body, text="Escolher", command=select).grid(row=row, column=2, sticky="e", padx=(8, 0))
        row += 1
    vars["output"] = tk.StringVar(value=str(Path.home() / "Videos" / "RATEC Testes"))
    ttk.Label(body, text="Pasta de saída").grid(row=row, column=0, sticky="w", pady=5)
    ttk.Entry(body, textvariable=vars["output"]).grid(row=row, column=1, sticky="ew", pady=5)
    def select_output():
        folder = filedialog.askdirectory()
        if folder:
            vars["output"].set(folder)
    ttk.Button(body, text="Escolher", command=select_output).grid(row=row, column=2, sticky="e", padx=(8, 0))
    row += 1
    ttk.Label(body, text="Roteiro de narração (opcional)").grid(row=row, column=0, sticky="nw", pady=5)
    narration = tk.Text(body, height=3, font=("Segoe UI", 10), wrap="word", bg="#e8eef8", fg="#102034")
    narration.grid(row=row, column=1, columnspan=2, sticky="ew", pady=5)
    row += 1
    ttk.Label(body, text="Se a narração ficar vazia, o editor gera um roteiro curto em português.").grid(row=row, column=0, columnspan=3, sticky="w", pady=(0, 8))
    row += 1
    buttons = ttk.Frame(body)
    buttons.grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
    status = tk.StringVar(value="Pronto para teste. Nenhum vídeo será publicado.")
    results = queue.Queue()
    busy = False
    last = None
    def start(is_demo):
        nonlocal busy
        if busy:
            return
        try:
            output_folder = vars["output"].get().strip()
            if not output_folder:
                raise ValueError("Selecione a pasta de saída.")
            if is_demo:
                task = lambda: demo(root, output_dir=output_folder)
            else:
                data = payload(vars["title"].get(), vars["price"].get(), vars["store"].get(),
                               vars["old"].get(), narration.get("1.0", "end").strip(),
                               vars["cta"].get(), HOOKS[vars["hook"].get()])
                opts = {key: vars[key].get() or None for key in ("photo", "footage", "music", "voice")}
                chosen = STYLES[vars["style"].get()]
                task = lambda: render(root, data, style=chosen, output_dir=output_folder, **opts)
            busy = True
            generate.configure(state="disabled")
            preview.configure(state="disabled")
            progress.start(14)
            status.set("Renderizando e validando vídeo local… Aguarde.")
            def work():
                try:
                    results.put((True, task()))
                except Exception as exc:
                    results.put((False, str(exc)))
            threading.Thread(target=work, daemon=True).start()
        except Exception as exc:
            messagebox.showerror("Confira os dados", str(exc))
    def open_last():
        if last:
            os.startfile(last["arquivo"])
        else:
            try:
                folder = Path(vars["output"].get()).expanduser().resolve()
                folder.mkdir(parents=True, exist_ok=True)
                os.startfile(str(folder))
            except OSError as exc:
                messagebox.showerror("Não foi possível abrir a pasta", str(exc))
    def tick():
        nonlocal busy, last
        try:
            ok, res = results.get_nowait()
        except queue.Empty:
            pass
        else:
            busy = False
            progress.stop()
            generate.configure(state="normal")
            preview.configure(state="normal")
            if ok:
                last = res
                status.set("MP4 validado • " + str(res["duracao"]) + " s • 1080×1920 • H.264/AAC")
                messagebox.showinfo("Vídeo criado", "Salvo em:\n" + res["arquivo"])
            else:
                status.set("Falha no teste. Confira o aviso.")
                messagebox.showerror("Falha no teste", res)
        window.after(150, tick)
    generate = ttk.Button(buttons, text="GERAR VÍDEO", style="Accent.TButton", command=lambda: start(False))
    generate.pack(side="left", padx=(0, 8))
    preview = ttk.Button(buttons, text="DEMONSTRAÇÃO AUTOMÁTICA", command=lambda: start(True))
    preview.pack(side="left", padx=(0, 8))
    ttk.Button(buttons, text="ABRIR RESULTADO", command=open_last).pack(side="left")
    progress = ttk.Progressbar(body, mode="indeterminate")
    progress.grid(row=row+1, column=0, columnspan=3, sticky="ew", pady=(8, 8))
    ttk.Label(body, textvariable=status, wraplength=800).grid(row=row+2, column=0, columnspan=3, sticky="w")
    def close():
        if busy:
            messagebox.showinfo("Renderização ativa", "Aguarde o teste acabar antes de fechar.")
        else:
            window.destroy()
    window.protocol("WM_DELETE_WINDOW", close)
    window.after(150, tick)
    window.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="Executa demonstração e grava relatório sem janela")
    args = parser.parse_args()
    root = project_root()
    if args.self_test:
        return self_test(root)
    gui(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
