import os
import re
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import yt_dlp

def formatar_tamanho(bytes_val):
    if not bytes_val:
        return ""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_val < 1024:
            return f"{bytes_val:.1f} {unit}"
        bytes_val /= 1024
    return f"{bytes_val:.1f} TB"

def formatar_tempo(segundos):
    if not segundos or segundos <= 0:
        return "--:--"
    m, s = divmod(int(segundos), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

class YouTubeDownloaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Video Downloader")
        self.root.geometry("520x260")
        self.root.resizable(False, False)

        # Pasta padrão
        self.pasta_destino = Path.home() / "Downloads"

        self.criar_widgets()

    def criar_widgets(self):
        main_frame = tk.Frame(self.root, padx=15, pady=15)
        main_frame.pack(fill="both", expand=True)

        # Campo URL
        tk.Label(main_frame, text="URL do Vídeo:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.entrada_url = tk.Entry(main_frame, font=("Segoe UI", 10), width=58)
        self.entrada_url.pack(fill="x", pady=(2, 10))

        # Campo Pasta de Destino
        tk.Label(main_frame, text="Salvar em:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        pasta_frame = tk.Frame(main_frame)
        pasta_frame.pack(fill="x", pady=(2, 10))

        self.entrada_pasta = tk.Entry(pasta_frame, font=("Segoe UI", 9), fg="#333333")
        self.entrada_pasta.insert(0, str(self.pasta_destino))
        self.entrada_pasta.pack(side="left", fill="x", expand=True, padx=(0, 5))

        btn_pasta = tk.Button(pasta_frame, text="Procurar...", command=self.selecionar_pasta, font=("Segoe UI", 8))
        btn_pasta.pack(side="right")

        # Barra de Progresso
        self.progress_bar = ttk.Progressbar(main_frame, orient="horizontal", mode="determinate")
        self.progress_bar.pack(fill="x", pady=(5, 5))

        # Label de Status / Progresso
        self.lbl_status = tk.Label(main_frame, text="Pronto para baixar", font=("Segoe UI", 9), fg="#555555")
        self.lbl_status.pack(anchor="w", pady=(0, 10))

        # Botão Baixar
        self.btn_baixar = tk.Button(
            main_frame,
            text="Baixar Vídeo",
            command=self.iniciar_download,
            bg="#0078d4",
            fg="white",
            activebackground="#005a9e",
            activeforeground="white",
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
            pady=4
        )
        self.btn_baixar.pack(fill="x")

    def selecionar_pasta(self):
        escolha = filedialog.askdirectory(initialdir=self.entrada_pasta.get() or str(self.pasta_destino))
        if escolha:
            self.entrada_pasta.delete(0, tk.END)
            self.entrada_pasta.insert(0, escolha)

    def atualizar_progresso(self, d):
        if d['status'] == 'downloading':
            total_bytes = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
            downloaded_bytes = d.get('downloaded_bytes') or 0
            speed = d.get('speed') or 0
            eta = d.get('eta') or 0

            percent = 0.0
            if total_bytes > 0:
                percent = (downloaded_bytes / total_bytes) * 100
                self.progress_bar['value'] = percent

            speed_str = f"{formatar_tamanho(speed)}/s" if speed else "Calculando..."
            eta_str = formatar_tempo(eta)

            texto = f"Baixando ({percent:.1f}%) | Vel: {speed_str} | Restante: {eta_str}"
            self.lbl_status.config(text=texto)
            self.root.update_idletasks()

        elif d['status'] == 'finished':
            self.lbl_status.config(text="Download concluído! Mesclando vídeo e áudio com FFmpeg...")
            self.progress_bar['value'] = 100
            self.root.update_idletasks()

    def iniciar_download(self):
        url = self.entrada_url.get().strip()
        if not url:
            messagebox.showerror("Erro", "Informe a URL do vídeo do YouTube.")
            return

        pasta_destino = Path(self.entrada_pasta.get().strip() or ".")
        if not pasta_destino.exists():
            try:
                pasta_destino.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                messagebox.showerror("Erro", f"Não foi possível criar o diretório de destino:\n{e}")
                return

        self.btn_baixar.config(state="disabled", text="Baixando...")
        self.progress_bar['value'] = 0
        self.lbl_status.config(text="Obtendo informações do vídeo...", fg="#555555")

        def tarefa():
            try:
                ydl_opts = {
                    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best',
                    'outtmpl': str(pasta_destino / '%(title)s.%(ext)s'),
                    'merge_output_format': 'mp4',
                    'progress_hooks': [self.atualizar_progresso],
                    'nocheckcertificate': True,
                    'quiet': True,
                    'no_warnings': True,
                }

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    video_title = info.get('title', 'Vídeo')

                self.lbl_status.config(text="Download concluído com sucesso!", fg="#107c10")
                messagebox.showinfo("Sucesso", f"Vídeo baixado e mesclado com sucesso!\n\nTítulo: {video_title}\nPasta: {pasta_destino}")

            except Exception as e:
                self.lbl_status.config(text="Erro ao baixar o vídeo.", fg="#d83b01")
                messagebox.showerror("Erro no Download", f"Ocorreu um erro ao processar o vídeo:\n\n{e}")

            finally:
                self.btn_baixar.config(state="normal", text="Baixar Vídeo")
                self.progress_bar['value'] = 0

        threading.Thread(target=tarefa, daemon=True).start()

if __name__ == "__main__":
    root = tk.Tk()
    app = YouTubeDownloaderApp(root)
    root.mainloop()
