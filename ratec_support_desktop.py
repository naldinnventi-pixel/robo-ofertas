"""Executável de demonstração local; nunca habilita envio real."""
import os
import sys
import base64
import tempfile
from urllib.request import Request, urlopen
from urllib.parse import urlencode
import threading
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
import webbrowser

from ratec_support import CONFIG, Store, SupportServer, init_config, read_config


def main():
    data = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RATEC" / "Atendimento"
    root = tk.Tk()
    root.title("RATEC | Central de atendimento")
    root.geometry("520x390")
    root.minsize(480, 365)
    root.configure(bg="#0b1018")
    try:
        if not (data / CONFIG).exists():
            init_config(data)
        cfg = read_config(data)
        store = Store(data / "tickets.sqlite", cfg["key"].encode())
        try:
            server = SupportServer(("127.0.0.1", 8766), store, cfg)
        except OSError:
            server = SupportServer(("127.0.0.1", 0), store, cfg)
    except Exception:
        messagebox.showerror("RATEC", "Não foi possível iniciar. Verifique a pasta local de atendimento e sua configuração.")
        root.destroy()
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    def label(value, size=11, color="#aab8c9"):
        return tk.Label(root,text=value,bg="#0b1018",fg=color,font=("Segoe UI",size),
                        wraplength=460,justify="left")
    def button(value, action):
        return tk.Button(root,text=value,command=action,bg="#62ddc1",fg="#09281f",
                         activebackground="#95e9d6",relief="flat",padx=15,pady=9,
                         font=("Segoe UI",11,"bold"),cursor="hand2")
    label("RATEC / ATENDIMENTO",15,"#62ddc1").pack(anchor="w",padx=25,pady=(22,8))
    label("Central de chamados",24,"#eef5ff").pack(anchor="w",padx=25)
    label("Modo de teste local. Nenhuma mensagem será enviada às redes sociais.").pack(anchor="w",padx=25,pady=(8,8))
    button("Abrir formulário do cliente",lambda:webbrowser.open(url+"/atendimento")).pack(fill="x",padx=25,pady=5)
    button("Abrir painel de relatórios",lambda:webbrowser.open(url+"/admin")).pack(fill="x",padx=25,pady=5)
    def copy_password():
        root.clipboard_clear()
        root.clipboard_append(cfg["admin_password"])
        messagebox.showinfo("RATEC", "Senha copiada. Use o usuário admin no navegador. Não compartilhe esta senha.")
    button("Copiar senha do administrador",copy_password).pack(fill="x",padx=25,pady=5)
    label("Os chamados ficam salvos neste computador, com dados criptografados.").pack(anchor="w",padx=25,pady=8)
    def close():
        server.shutdown()
        server.server_close()
        root.destroy()
    root.protocol("WM_DELETE_WINDOW",close)
    root.mainloop()


def self_test():
    """QA do binário empacotado em banco temporário, sem abrir janela ou chamar APIs."""
    tk.Tcl().eval("info patchlevel")
    with tempfile.TemporaryDirectory(prefix="ratec-support-qa-") as temp:
        data = Path(temp)
        init_config(data)
        cfg = read_config(data)
        store = Store(data / "tickets.sqlite", cfg["key"].encode())
        server = SupportServer(("127.0.0.1", 0), store, cfg)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            with urlopen(origin+"/atendimento",timeout=5) as response:
                assert b"RATEC" in response.read()
            body = urlencode({"name":"Teste binario","description":"Notebook liga mas nao da video","consent":"yes"}).encode()
            with urlopen(Request(origin+"/atendimento",data=body,
                                 headers={"Content-Type":"application/x-www-form-urlencoded"}),timeout=5) as response:
                assert response.status == 200
            t = store.tickets()[0]
            assert t["report"]["case"] == "sem_video"
            auth = "Basic "+base64.b64encode(("admin:"+cfg["admin_password"]).encode()).decode()
            with urlopen(Request(origin+"/admin/"+t["id"]+"?format=txt",
                                 headers={"Authorization":auth}),timeout=5) as response:
                assert b"Teste binario" in response.read()
            assert b"Teste binario" not in (data/"tickets.sqlite").read_bytes()
        finally:
            server.shutdown()
            server.server_close()
            worker.join(5)


if __name__=="__main__":
    if "--self-test" in sys.argv:
        try:
            self_test()
        except Exception:
            sys.exit(1)
        sys.exit(0)
    main()
