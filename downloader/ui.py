from io import BytesIO
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from PIL import Image

from .config import (
    APP_TITLE,
    APP_VERSION,
    DownloadItem,
    NAVEGADORES_COOKIES,
    QUALIDADE_PRESETS,
    TEMAS_UI,
    VideoPreview,
    abrir_arquivo_no_sistema,
    abrir_pasta_no_sistema,
    carregar_config,
    detectar_plataforma,
    formatar_tempo,
    normalizar_url,
    revelar_arquivo_no_explorer,
    salvar_config,
    tempo_para_segundos,
    validar_tempo_corte,
    validar_url,
)
from .engine import (
    DownloadCanceladoError,
    EngineEnvironment,
    atualizar_motor_ytdlp,
    buscar_previa_video,
    executar_download,
    inspecionar_ambiente,
)


class VideoDownloaderApp(ctk.CTk):
    def __init__(self, config_path: Path | None = None):
        super().__init__()
        self._config_path = config_path
        self.config_dados = carregar_config(self._config_path)

        tema_salvo = self.config_dados.get("tema", "Escuro")
        if tema_salvo not in TEMAS_UI:
            tema_salvo = "Escuro"
        ctk.set_appearance_mode(TEMAS_UI[tema_salvo])
        ctk.set_default_color_theme("blue")

        self.title(f"{APP_TITLE} — YouTube, X, TikTok e mais")
        self.geometry("940x740")
        self.minsize(840, 640)
        self._aplicar_icone()

        self.env: EngineEnvironment = inspecionar_ambiente()

        self.fila: dict[str, DownloadItem] = {}
        self.ordem_fila: list[str] = []
        self._contador_itens = 0

        self.baixando = False
        self.atualizando_motor = False
        self.buscando_previa = False
        self.item_atual_id: str | None = None
        self.cancelar_evento = threading.Event()
        self._thumb_ref: ctk.CTkImage | None = None
        self._progress_indeterminado = False

        # Variáveis de estado
        self.var_url = tk.StringVar()
        self.var_plataforma = tk.StringVar(value="YouTube, X, TikTok, Instagram e +1000 sites")
        self.var_pasta = tk.StringVar(value=self.config_dados["pasta_destino"])

        qualidade_inicial = self.config_dados["qualidade"]
        if qualidade_inicial not in QUALIDADE_PRESETS:
            qualidade_inicial = "Melhor disponível (Vídeo + Áudio)"
        self.var_qualidade = tk.StringVar(value=qualidade_inicial)

        cookies_inicial = self.config_dados["navegador_cookies"]
        if cookies_inicial not in NAVEGADORES_COOKIES:
            cookies_inicial = "Nenhum (padrão)"
        self.var_cookies = tk.StringVar(value=cookies_inicial)
        self.var_cookiefile = tk.StringVar(value=self.config_dados.get("cookiefile", ""))

        self.var_playlist = tk.BooleanVar(value=bool(self.config_dados.get("baixar_playlist", False)))
        self.var_legendas = tk.BooleanVar(value=bool(self.config_dados.get("baixar_legendas", False)))
        self.var_subpasta = tk.BooleanVar(value=bool(self.config_dados.get("subpasta_plataforma", False)))
        self.var_inicio = tk.StringVar()
        self.var_fim = tk.StringVar()
        self.var_tema = tk.StringVar(value=tema_salvo)

        self.var_url.trace_add("write", self._ao_editar_url)

        self._criar_widgets()
        self._aplicar_estilo_treeview()
        self._atualizar_visibilidade_cookiefile()
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)

    def _aplicar_icone(self):
        from .config import get_app_dir
        import sys

        candidatos = [get_app_dir() / "assets" / "app.ico"]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidatos.insert(0, Path(meipass) / "assets" / "app.ico")
        for ico in candidatos:
            if ico.is_file():
                try:
                    self.iconbitmap(str(ico))
                except Exception:
                    pass
                break

    # --- Construção da Interface ---
    def _criar_widgets(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=16, pady=14)

        # 1. Cabeçalho
        header = ctk.CTkFrame(container, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))

        titulo_box = ctk.CTkFrame(header, fg_color="transparent")
        titulo_box.pack(side="left")
        ctk.CTkLabel(
            titulo_box,
            text=APP_TITLE,
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            titulo_box,
            text="Baixe vídeos e áudios do YouTube, X, TikTok, Instagram e +1000 sites",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=("gray35", "gray70"),
        ).pack(anchor="w")

        controles_topo = ctk.CTkFrame(header, fg_color="transparent")
        controles_topo.pack(side="right", anchor="e")

        self.btn_atualizar = ctk.CTkButton(
            controles_topo,
            text="Atualizar motor",
            width=125,
            height=30,
            fg_color=("gray82", "gray25"),
            hover_color=("gray72", "gray32"),
            text_color=("gray10", "gray92"),
            command=self.atualizar_motor,
        )
        self.btn_atualizar.pack(side="left", padx=(0, 8))

        ctk.CTkOptionMenu(
            controles_topo,
            values=list(TEMAS_UI.keys()),
            variable=self.var_tema,
            width=105,
            height=30,
            command=self._ao_trocar_tema,
        ).pack(side="left")

        # Aviso de FFmpeg ausente
        if not self.env.ffmpeg_path:
            aviso = ctk.CTkFrame(container, fg_color=("#fff4ce", "#4a3800"), corner_radius=8)
            aviso.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(
                aviso,
                text="Aviso: FFmpeg não encontrado. Mesclagem em alta qualidade, cortes e conversão MP3/M4A exigem FFmpeg.",
                text_color=("#6b4e00", "#ffd966"),
                font=ctk.CTkFont(family="Segoe UI", size=12),
            ).pack(padx=12, pady=7, anchor="w")

        # 2. Card da URL + Prévia
        url_card = ctk.CTkFrame(container, corner_radius=10)
        url_card.pack(fill="x", pady=(0, 10))

        url_top = ctk.CTkFrame(url_card, fg_color="transparent")
        url_top.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(
            url_top,
            text="URL do Vídeo",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")
        self.lbl_plataforma = ctk.CTkLabel(
            url_top,
            textvariable=self.var_plataforma,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray40", "gray68"),
        )
        self.lbl_plataforma.pack(side="right")

        url_row = ctk.CTkFrame(url_card, fg_color="transparent")
        url_row.pack(fill="x", padx=12, pady=(0, 10))

        self.entrada_url = ctk.CTkEntry(
            url_row,
            textvariable=self.var_url,
            placeholder_text="Cole o link do YouTube, X (Twitter), TikTok, Instagram...",
            height=34,
            font=ctk.CTkFont(family="Segoe UI", size=13),
        )
        self.entrada_url.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entrada_url.bind("<Return>", lambda _e: self._acao_enter_url())

        ctk.CTkButton(url_row, text="Colar", width=70, height=34, command=self.colar_url).pack(
            side="left", padx=(0, 6)
        )
        self.btn_previa = ctk.CTkButton(
            url_row,
            text="Prévia",
            width=75,
            height=34,
            fg_color=("gray80", "gray28"),
            hover_color=("gray70", "gray36"),
            text_color=("gray10", "gray92"),
            command=self.carregar_previa,
        )
        self.btn_previa.pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            url_row,
            text="+ Fila",
            width=72,
            height=34,
            fg_color=("gray80", "gray28"),
            hover_color=("gray70", "gray36"),
            text_color=("gray10", "gray92"),
            command=self.adicionar_url_a_fila,
        ).pack(side="left")

        # Painel de prévia (oculto até ser solicitado)
        self.preview_frame = ctk.CTkFrame(url_card, corner_radius=8, fg_color=("gray90", "gray17"))
        self.lbl_thumb = ctk.CTkLabel(self.preview_frame, text="", width=144, height=81)
        self.lbl_thumb.pack(side="left", padx=(10, 12), pady=8)

        preview_info = ctk.CTkFrame(self.preview_frame, fg_color="transparent")
        preview_info.pack(side="left", fill="both", expand=True, pady=8)

        self.lbl_prev_titulo = ctk.CTkLabel(
            preview_info,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            anchor="w",
            justify="left",
            wraplength=560,
        )
        self.lbl_prev_titulo.pack(fill="x", anchor="w")

        self.lbl_prev_meta = ctk.CTkLabel(
            preview_info,
            text="",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray35", "gray70"),
            anchor="w",
        )
        self.lbl_prev_meta.pack(fill="x", anchor="w", pady=(4, 0))

        ctk.CTkButton(
            self.preview_frame,
            text="×",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=("gray80", "gray28"),
            text_color=("gray20", "gray80"),
            command=self._ocultar_previa,
        ).pack(side="right", anchor="n", padx=6, pady=6)

        # 3. Card de Destino e Opções
        self.opcoes_card = ctk.CTkFrame(container, corner_radius=10)
        self.opcoes_card.pack(fill="x", pady=(0, 10))

        # Pasta
        pasta_row = ctk.CTkFrame(self.opcoes_card, fg_color="transparent")
        pasta_row.pack(fill="x", padx=12, pady=(10, 8))
        ctk.CTkLabel(
            pasta_row,
            text="Salvar em:",
            width=72,
            anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")
        self.entrada_pasta = ctk.CTkEntry(pasta_row, textvariable=self.var_pasta, height=30)
        self.entrada_pasta.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            pasta_row,
            text="Procurar...",
            width=92,
            height=30,
            fg_color=("gray80", "gray28"),
            hover_color=("gray70", "gray36"),
            text_color=("gray10", "gray92"),
            command=self.selecionar_pasta,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            pasta_row,
            text="Abrir pasta",
            width=92,
            height=30,
            fg_color=("gray80", "gray28"),
            hover_color=("gray70", "gray36"),
            text_color=("gray10", "gray92"),
            command=self.abrir_pasta_destino,
        ).pack(side="left")

        # Qualidade + Cookies
        selects_row = ctk.CTkFrame(self.opcoes_card, fg_color="transparent")
        selects_row.pack(fill="x", padx=12, pady=(0, 8))

        col_q = ctk.CTkFrame(selects_row, fg_color="transparent")
        col_q.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkLabel(
            col_q,
            text="Qualidade / Formato",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(anchor="w")
        self.combo_qualidade = ctk.CTkComboBox(
            col_q,
            values=list(QUALIDADE_PRESETS.keys()),
            variable=self.var_qualidade,
            state="readonly",
            height=30,
            command=lambda _v: self._persistir_config(),
        )
        self.combo_qualidade.pack(fill="x", pady=(2, 0))

        col_c = ctk.CTkFrame(selects_row, fg_color="transparent")
        col_c.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            col_c,
            text="Cookies (X / Instagram / vídeos restritos)",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(anchor="w")
        self.combo_cookies = ctk.CTkComboBox(
            col_c,
            values=list(NAVEGADORES_COOKIES.keys()),
            variable=self.var_cookies,
            state="readonly",
            height=30,
            command=self._ao_trocar_cookies,
        )
        self.combo_cookies.pack(fill="x", pady=(2, 0))

        # Linha condicional cookies.txt
        self.cookiefile_frame = ctk.CTkFrame(self.opcoes_card, fg_color="transparent")
        ctk.CTkLabel(
            self.cookiefile_frame,
            text="cookies.txt:",
            width=72,
            anchor="w",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="left")
        ctk.CTkEntry(self.cookiefile_frame, textvariable=self.var_cookiefile, height=28).pack(
            side="left", fill="x", expand=True, padx=(0, 6)
        )
        ctk.CTkButton(
            self.cookiefile_frame,
            text="Selecionar...",
            width=96,
            height=28,
            command=self.selecionar_cookiefile,
        ).pack(side="left")

        # Linha de recursos extras: Recorte + Checkboxes
        self.extras_row = ctk.CTkFrame(self.opcoes_card, fg_color="transparent")
        self.extras_row.pack(fill="x", padx=12, pady=(2, 10))

        ctk.CTkLabel(
            self.extras_row,
            text="Recorte (opcional):",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        ).pack(side="left", padx=(0, 6))
        ctk.CTkEntry(
            self.extras_row,
            textvariable=self.var_inicio,
            placeholder_text="00:00",
            width=68,
            height=26,
        ).pack(side="left")
        ctk.CTkLabel(self.extras_row, text="até", font=ctk.CTkFont(size=11)).pack(side="left", padx=5)
        ctk.CTkEntry(
            self.extras_row,
            textvariable=self.var_fim,
            placeholder_text="01:30",
            width=68,
            height=26,
        ).pack(side="left", padx=(0, 16))

        ctk.CTkCheckBox(
            self.extras_row,
            text="Legendas (PT/EN)",
            variable=self.var_legendas,
            checkbox_width=18,
            checkbox_height=18,
            command=self._persistir_config,
        ).pack(side="left", padx=(0, 12))
        ctk.CTkCheckBox(
            self.extras_row,
            text="Subpasta por site",
            variable=self.var_subpasta,
            checkbox_width=18,
            checkbox_height=18,
            command=self._persistir_config,
        ).pack(side="left", padx=(0, 12))
        ctk.CTkCheckBox(
            self.extras_row,
            text="Permitir playlist",
            variable=self.var_playlist,
            checkbox_width=18,
            checkbox_height=18,
            command=self._persistir_config,
        ).pack(side="left")

        # 4. Ação Principal + Progresso
        acoes_row = ctk.CTkFrame(container, fg_color="transparent")
        acoes_row.pack(fill="x", pady=(0, 8))

        self.btn_baixar = ctk.CTkButton(
            acoes_row,
            text="Baixar Agora",
            height=38,
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            command=self.iniciar_ou_enfileirar,
        )
        self.btn_baixar.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_cancelar = ctk.CTkButton(
            acoes_row,
            text="Cancelar",
            width=120,
            height=38,
            fg_color="#c42b1c",
            hover_color="#9e2014",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            state="disabled",
            command=self.cancelar_download,
        )
        self.btn_cancelar.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(container, height=10)
        self.progress_bar.pack(fill="x", pady=(0, 4))
        self.progress_bar.set(0)

        self.lbl_status = ctk.CTkLabel(
            container,
            text="Pronto para baixar",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=("gray30", "gray78"),
            anchor="w",
        )
        self.lbl_status.pack(fill="x", pady=(0, 8))

        # 5. Card da Fila de Downloads
        fila_card = ctk.CTkFrame(container, corner_radius=10)
        fila_card.pack(fill="both", expand=True)

        fila_header = ctk.CTkFrame(fila_card, fg_color="transparent")
        fila_header.pack(fill="x", padx=12, pady=(10, 6))

        self.lbl_fila = ctk.CTkLabel(
            fila_header,
            text="Fila de Downloads (0)",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        )
        self.lbl_fila.pack(side="left")

        btn_cfg = {
            "height": 26,
            "fg_color": ("gray82", "gray26"),
            "hover_color": ("gray72", "gray34"),
            "text_color": ("gray10", "gray92"),
            "font": ctk.CTkFont(family="Segoe UI", size=11),
        }
        ctk.CTkButton(fila_header, text="Limpar concluídos", width=116, command=self.limpar_concluidos, **btn_cfg).pack(
            side="right"
        )
        ctk.CTkButton(fila_header, text="Remover", width=70, command=self.remover_selecionado, **btn_cfg).pack(
            side="right", padx=(0, 6)
        )
        ctk.CTkButton(
            fila_header, text="Tentar novamente", width=115, command=self.tentar_novamente_selecionado, **btn_cfg
        ).pack(side="right", padx=(0, 6))
        ctk.CTkButton(fila_header, text="Ver erro", width=68, command=self.ver_erro_selecionado, **btn_cfg).pack(
            side="right", padx=(0, 6)
        )
        ctk.CTkButton(
            fila_header, text="Mostrar na pasta", width=110, command=self.mostrar_selecionado_na_pasta, **btn_cfg
        ).pack(side="right", padx=(0, 6))
        ctk.CTkButton(fila_header, text="Abrir vídeo", width=84, command=self.abrir_video_selecionado, **btn_cfg).pack(
            side="right", padx=(0, 6)
        )

        tree_wrap = ctk.CTkFrame(fila_card, fg_color="transparent")
        tree_wrap.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        colunas = ("plataforma", "titulo", "qualidade", "status")
        self.tree = ttk.Treeview(tree_wrap, columns=colunas, show="headings", selectmode="extended")
        self.tree.heading("plataforma", text="Plataforma")
        self.tree.heading("titulo", text="Vídeo / URL")
        self.tree.heading("qualidade", text="Qualidade")
        self.tree.heading("status", text="Status")

        self.tree.column("plataforma", width=105, minwidth=85, stretch=False)
        self.tree.column("titulo", width=410, minwidth=200, stretch=True)
        self.tree.column("qualidade", width=185, minwidth=130, stretch=False)
        self.tree.column("status", width=120, minwidth=95, stretch=False)

        scrollbar = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<Double-1>", lambda _e: self._ao_duplo_clique_fila())

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 6. Rodapé
        self.lbl_rodape = ctk.CTkLabel(
            container,
            text=self._texto_rodape(),
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=("gray42", "gray62"),
            anchor="e",
        )
        self.lbl_rodape.pack(fill="x", pady=(6, 0))

    def _texto_rodape(self) -> str:
        ffmpeg_txt = "OK" if self.env.ffmpeg_path else "Não encontrado"
        return (
            f"yt-dlp {self.env.ytdlp_version}  |  FFmpeg: {ffmpeg_txt}  |  "
            f"JS: {self.env.js_status}  |  v{APP_VERSION}"
        )

    def _aplicar_estilo_treeview(self):
        modo_escuro = ctk.get_appearance_mode().lower() == "dark"
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        if modo_escuro:
            bg, fg = "#212121", "#e8e8e8"
            hdr_bg, hdr_fg = "#2b2b2b", "#f0f0f0"
            sel_bg, sel_fg = "#1f538d", "#ffffff"
            cor_ok, cor_err, cor_canc, cor_dl = "#6ccb5f", "#ff6b6b", "#f0c674", "#66b2ff"
        else:
            bg, fg = "#ffffff", "#1a1a1a"
            hdr_bg, hdr_fg = "#e9ecef", "#222222"
            sel_bg, sel_fg = "#0078d4", "#ffffff"
            cor_ok, cor_err, cor_canc, cor_dl = "#107c10", "#c50f1f", "#8a6d3b", "#005a9e"

        style.configure(
            "Treeview",
            background=bg,
            foreground=fg,
            fieldbackground=bg,
            borderwidth=0,
            rowheight=27,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=hdr_bg,
            foreground=hdr_fg,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Treeview", background=[("selected", sel_bg)], foreground=[("selected", sel_fg)])
        style.map("Treeview.Heading", background=[("active", hdr_bg)])

        self.tree.tag_configure("concluido", foreground=cor_ok)
        self.tree.tag_configure("erro", foreground=cor_err)
        self.tree.tag_configure("cancelado", foreground=cor_canc)
        self.tree.tag_configure("baixando", foreground=cor_dl)

    # --- Eventos de UI ---
    def _ao_trocar_tema(self, escolha: str):
        ctk.set_appearance_mode(TEMAS_UI.get(escolha, "Dark"))
        self.after(60, self._aplicar_estilo_treeview)
        self._persistir_config()

    def _ao_editar_url(self, *_args):
        url = self.var_url.get().strip()
        if not url:
            self.var_plataforma.set("YouTube, X, TikTok, Instagram e +1000 sites")
            self.lbl_plataforma.configure(text_color=("gray40", "gray68"))
            return
        plataforma = detectar_plataforma(url)
        if plataforma:
            self.var_plataforma.set(f"Detectado: {plataforma}")
            self.lbl_plataforma.configure(text_color=("#0067c0", "#66b2ff"))
        else:
            self.var_plataforma.set("URL incompleta ou inválida")
            self.lbl_plataforma.configure(text_color=("#c50f1f", "#ff6b6b"))

    def _ao_trocar_cookies(self, _escolha: str):
        self._atualizar_visibilidade_cookiefile()
        if NAVEGADORES_COOKIES.get(self.var_cookies.get()) == "cookiefile" and not self.var_cookiefile.get().strip():
            self.selecionar_cookiefile()
        self._persistir_config()

    def _atualizar_visibilidade_cookiefile(self):
        if NAVEGADORES_COOKIES.get(self.var_cookies.get()) == "cookiefile":
            self.cookiefile_frame.pack(fill="x", padx=12, pady=(0, 8), before=self.extras_row)
        else:
            self.cookiefile_frame.pack_forget()

    def _acao_enter_url(self):
        if self.baixando:
            self.adicionar_url_a_fila()
        else:
            self.iniciar_ou_enfileirar()

    def _persistir_config(self):
        salvar_config(
            {
                "pasta_destino": self.var_pasta.get().strip() or str(Path.home() / "Downloads"),
                "qualidade": self.var_qualidade.get(),
                "navegador_cookies": self.var_cookies.get(),
                "cookiefile": self.var_cookiefile.get().strip(),
                "baixar_playlist": bool(self.var_playlist.get()),
                "baixar_legendas": bool(self.var_legendas.get()),
                "subpasta_plataforma": bool(self.var_subpasta.get()),
                "tema": self.var_tema.get(),
            },
            self._config_path,
        )

    def colar_url(self):
        try:
            texto = self.clipboard_get().strip()
        except tk.TclError:
            return
        if texto:
            self.var_url.set(texto)
            self.entrada_url.icursor(tk.END)
            self.entrada_url.focus_set()

    def selecionar_pasta(self):
        atual = self.var_pasta.get().strip() or str(Path.home() / "Downloads")
        escolha = filedialog.askdirectory(initialdir=atual)
        if escolha:
            self.var_pasta.set(escolha)
            self._persistir_config()

    def selecionar_cookiefile(self):
        escolha = filedialog.askopenfilename(
            title="Selecionar arquivo cookies.txt",
            filetypes=[("Arquivos de cookies", "*.txt"), ("Todos os arquivos", "*.*")],
        )
        if escolha:
            self.var_cookiefile.set(escolha)
            self._persistir_config()

    def abrir_pasta_destino(self):
        caminho = Path(self.var_pasta.get().strip() or str(Path.home() / "Downloads"))
        try:
            abrir_pasta_no_sistema(caminho)
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível abrir a pasta:\n{e}")

    # --- Pré-visualização de Vídeo ---
    def _ocultar_previa(self):
        self.preview_frame.pack_forget()

    def carregar_previa(self):
        if self.buscando_previa:
            return
        url = normalizar_url(self.var_url.get())
        if not validar_url(url):
            messagebox.showerror("URL inválida", "Cole uma URL válida antes de buscar a prévia.")
            return

        self.buscando_previa = True
        self.btn_previa.configure(state="disabled", text="...")
        self.lbl_status.configure(text="Buscando prévia do vídeo...")

        navegador = NAVEGADORES_COOKIES.get(self.var_cookies.get())
        cookiefile = self.var_cookiefile.get().strip()

        def worker():
            try:
                previa = buscar_previa_video(url, self.env, navegador, cookiefile)
                self._agendar_ui(self._exibir_previa, previa)
            except Exception as e:
                self._agendar_ui(self._erro_previa, str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _exibir_previa(self, previa: VideoPreview):
        self.buscando_previa = False
        self.btn_previa.configure(state="normal", text="Prévia")

        self.lbl_prev_titulo.configure(text=previa.titulo)
        meta_partes = [previa.plataforma]
        if previa.canal:
            meta_partes.append(previa.canal)
        if previa.duracao:
            meta_partes.append(f"Duração: {formatar_tempo(previa.duracao)}")
        if previa.resolucao_max:
            meta_partes.append(f"Máx: {previa.resolucao_max}")
        self.lbl_prev_meta.configure(text="  •  ".join(meta_partes))

        if previa.thumbnail_bytes:
            try:
                img = Image.open(BytesIO(previa.thumbnail_bytes)).convert("RGB")
                img.thumbnail((144, 81))
                self._thumb_ref = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
                self.lbl_thumb.configure(image=self._thumb_ref, text="")
            except Exception:
                self._thumb_ref = None
                self.lbl_thumb.configure(image=None, text="Sem capa")
        else:
            self._thumb_ref = None
            self.lbl_thumb.configure(image=None, text="Sem capa")

        self.preview_frame.pack(fill="x", padx=12, pady=(0, 10))
        self.lbl_status.configure(text=f"Prévia carregada: {previa.titulo}")

    def _erro_previa(self, erro: str):
        self.buscando_previa = False
        self.btn_previa.configure(state="normal", text="Prévia")
        self.lbl_status.configure(text="Não foi possível carregar a prévia.")
        messagebox.showerror("Erro na Prévia", f"Não foi possível obter os dados do vídeo:\n\n{erro}")

    # --- Atualização do Motor yt-dlp ---
    def atualizar_motor(self):
        if self.atualizando_motor or self.baixando:
            messagebox.showinfo(
                "Aguarde",
                "Aguarde o término do download ou atualização atual antes de atualizar o motor.",
            )
            return

        self.atualizando_motor = True
        self.btn_atualizar.configure(state="disabled", text="Atualizando...")
        self._definir_barra_indeterminada()
        self.lbl_status.configure(text="Verificando atualizações do motor yt-dlp...")

        def worker():
            ok, msg, novo_env = atualizar_motor_ytdlp(self.env)
            self._agendar_ui(self._fim_atualizacao_motor, ok, msg, novo_env)

        threading.Thread(target=worker, daemon=True).start()

    def _fim_atualizacao_motor(self, ok: bool, msg: str, novo_env: EngineEnvironment):
        self.atualizando_motor = False
        self.env = novo_env
        self.btn_atualizar.configure(state="normal", text="Atualizar motor")
        self._definir_barra_determinada(0)
        self.lbl_rodape.configure(text=self._texto_rodape())
        if ok:
            self.lbl_status.configure(text=f"Motor atualizado: yt-dlp {self.env.ytdlp_version}")
            messagebox.showinfo("Motor Atualizado", msg)
        else:
            self.lbl_status.configure(text="Não foi possível atualizar o motor.")
            messagebox.showerror("Erro ao Atualizar Motor", msg)

    # --- Gerenciamento da Fila ---
    def _obter_config_atual_download(self):
        pasta_str = self.var_pasta.get().strip() or str(Path.home() / "Downloads")
        pasta_destino = Path(pasta_str)
        try:
            pasta_destino.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível criar o diretório de destino:\n{e}")
            return None

        qualidade = self.var_qualidade.get()
        preset = QUALIDADE_PRESETS[qualidade]
        if preset.get("audio_only") and not self.env.ffmpeg_path:
            messagebox.showerror(
                "FFmpeg obrigatório",
                "A extração para MP3/M4A exige o FFmpeg disponível.",
            )
            return None

        navegador_cookies = NAVEGADORES_COOKIES.get(self.var_cookies.get())
        cookiefile = self.var_cookiefile.get().strip()
        if navegador_cookies == "cookiefile":
            if not cookiefile or not Path(cookiefile).is_file():
                messagebox.showerror(
                    "Arquivo cookies.txt não encontrado",
                    "Selecione um arquivo cookies.txt válido ou mude a opção de cookies.",
                )
                return None

        inicio = self.var_inicio.get().strip()
        fim = self.var_fim.get().strip()
        if not validar_tempo_corte(inicio) or not validar_tempo_corte(fim):
            messagebox.showerror(
                "Horário de recorte inválido",
                "Use o formato MM:SS ou HH:MM:SS (ex.: 00:30 até 02:15) ou deixe em branco.",
            )
            return None
        if inicio and fim:
            s_ini = tempo_para_segundos(inicio)
            s_fim = tempo_para_segundos(fim)
            if s_ini is not None and s_fim is not None and s_fim <= s_ini:
                messagebox.showerror(
                    "Recorte inválido",
                    "O tempo final deve ser maior que o tempo inicial.",
                )
                return None

        return (
            pasta_destino,
            qualidade,
            navegador_cookies,
            cookiefile,
            bool(self.var_playlist.get()),
            bool(self.var_legendas.get()),
            bool(self.var_subpasta.get()),
            inicio,
            fim,
        )

    def _criar_item_da_ui(self) -> DownloadItem | None:
        url_bruta = self.var_url.get().strip()
        if not url_bruta:
            return None

        url = normalizar_url(url_bruta)
        if not validar_url(url):
            messagebox.showerror(
                "URL inválida",
                "Informe uma URL válida (ex.: YouTube, X/Twitter, TikTok, Instagram).",
            )
            return None

        cfg = self._obter_config_atual_download()
        if cfg is None:
            return None
        (
            pasta_destino,
            qualidade,
            navegador_cookies,
            cookiefile,
            baixar_playlist,
            baixar_legendas,
            subpasta_plataforma,
            corte_inicio,
            corte_fim,
        ) = cfg

        self._persistir_config()

        self._contador_itens += 1
        item_id = f"item_{self._contador_itens}"
        item = DownloadItem(
            item_id=item_id,
            url=url,
            plataforma=detectar_plataforma(url) or "Site",
            qualidade=qualidade,
            pasta_destino=pasta_destino,
            navegador_cookies=navegador_cookies,
            cookiefile=cookiefile,
            baixar_playlist=baixar_playlist,
            baixar_legendas=baixar_legendas,
            subpasta_plataforma=subpasta_plataforma,
            corte_inicio=corte_inicio,
            corte_fim=corte_fim,
        )

        self.fila[item_id] = item
        self.ordem_fila.append(item_id)
        self.tree.insert(
            "",
            "end",
            iid=item_id,
            values=(item.plataforma, item.titulo, item.qualidade, item.status),
        )
        self.var_url.set("")
        self.var_inicio.set("")
        self.var_fim.set("")
        self._ocultar_previa()
        self._atualizar_contador_fila()
        return item

    def adicionar_url_a_fila(self):
        if not self.var_url.get().strip():
            messagebox.showinfo("URL vazia", "Cole uma URL antes de adicionar à fila.")
            return
        item = self._criar_item_da_ui()
        if item and not self.baixando:
            self.lbl_status.configure(
                text=f"Adicionado à fila ({self._contar_pendentes()} pendente(s)). Clique em 'Baixar Agora' para iniciar."
            )

    def iniciar_ou_enfileirar(self):
        if self.var_url.get().strip():
            item = self._criar_item_da_ui()
            if item is None:
                return

        if self.baixando:
            self.lbl_status.configure(
                text=f"Adicionado à fila. Restam {self._contar_pendentes()} vídeo(s) aguardando."
            )
            return

        if self._contar_pendentes() == 0:
            messagebox.showerror(
                "Nada para baixar",
                "Informe uma URL ou adicione vídeos à fila antes de baixar.",
            )
            return

        self._iniciar_worker_fila()

    def _item_selecionado(self) -> DownloadItem | None:
        selecionados = self.tree.selection()
        if not selecionados:
            return None
        return self.fila.get(selecionados[0])

    def _ao_duplo_clique_fila(self):
        item = self._item_selecionado()
        if not item:
            return
        if item.status == "Concluído" and item.arquivo_final and Path(item.arquivo_final).is_file():
            self.abrir_video_selecionado()
        elif item.erro:
            self.ver_erro_selecionado()
        else:
            messagebox.showinfo(
                f"Status — {item.plataforma}",
                f"URL: {item.url}\nStatus: {item.status}\nPasta: {item.pasta_efetiva}",
            )

    def abrir_video_selecionado(self):
        item = self._item_selecionado()
        if not item:
            return
        if item.arquivo_final and Path(item.arquivo_final).is_file():
            try:
                abrir_arquivo_no_sistema(Path(item.arquivo_final))
            except Exception as e:
                messagebox.showerror("Erro", f"Não foi possível abrir o arquivo:\n{e}")
        else:
            messagebox.showinfo(
                "Arquivo indisponível",
                "Este item ainda não foi concluído ou o arquivo foi movido.",
            )

    def mostrar_selecionado_na_pasta(self):
        item = self._item_selecionado()
        if not item:
            return
        alvo = Path(item.arquivo_final) if item.arquivo_final else item.pasta_efetiva
        try:
            revelar_arquivo_no_explorer(alvo)
        except Exception as e:
            messagebox.showerror("Erro", f"Não foi possível abrir a pasta:\n{e}")

    def ver_erro_selecionado(self):
        item = self._item_selecionado()
        if not item:
            return
        if item.erro:
            messagebox.showerror(
                f"Detalhes do erro — {item.plataforma}",
                f"URL: {item.url}\n\n{item.erro}",
            )
        else:
            messagebox.showinfo(
                f"Status — {item.plataforma}",
                f"URL: {item.url}\nStatus: {item.status}\nPasta: {item.pasta_efetiva}",
            )

    def remover_selecionado(self):
        selecionados = self.tree.selection()
        if not selecionados:
            return
        for iid in selecionados:
            if iid == self.item_atual_id and self.baixando:
                messagebox.showwarning(
                    "Em andamento",
                    "Não é possível remover o item em download. Clique em 'Cancelar' primeiro.",
                )
                continue
            self.fila.pop(iid, None)
            if iid in self.ordem_fila:
                self.ordem_fila.remove(iid)
            if self.tree.exists(iid):
                self.tree.delete(iid)
        self._atualizar_contador_fila()

    def limpar_concluidos(self):
        for iid in list(self.ordem_fila):
            item = self.fila.get(iid)
            if item and item.status in ("Concluído", "Cancelado", "Erro"):
                self.fila.pop(iid, None)
                self.ordem_fila.remove(iid)
                if self.tree.exists(iid):
                    self.tree.delete(iid)
        self._atualizar_contador_fila()

    def tentar_novamente_selecionado(self):
        selecionados = self.tree.selection()
        if not selecionados:
            return

        cfg = self._obter_config_atual_download()
        if cfg is None:
            return
        (
            pasta_destino,
            qualidade,
            navegador_cookies,
            cookiefile,
            baixar_playlist,
            baixar_legendas,
            subpasta_plataforma,
            corte_inicio,
            corte_fim,
        ) = cfg
        self._persistir_config()

        reagendados = 0
        for iid in selecionados:
            item = self.fila.get(iid)
            if item and item.status in ("Erro", "Cancelado"):
                item.pasta_destino = pasta_destino
                item.qualidade = qualidade
                item.navegador_cookies = navegador_cookies
                item.cookiefile = cookiefile
                item.baixar_playlist = baixar_playlist
                item.baixar_legendas = baixar_legendas
                item.subpasta_plataforma = subpasta_plataforma
                if corte_inicio or corte_fim:
                    item.corte_inicio = corte_inicio
                    item.corte_fim = corte_fim
                item.status = "Na fila"
                item.erro = ""
                self._atualizar_linha_tree(item)
                reagendados += 1
        if reagendados > 0 and not self.baixando:
            self._iniciar_worker_fila()

    def _contar_pendentes(self) -> int:
        return sum(1 for iid in self.ordem_fila if self.fila[iid].status == "Na fila")

    def _atualizar_contador_fila(self):
        total = len(self.ordem_fila)
        pendentes = self._contar_pendentes()
        texto = f"Fila de Downloads ({total}"
        if pendentes:
            texto += f" — {pendentes} na fila"
        texto += ")"
        self.lbl_fila.configure(text=texto)

    def _atualizar_linha_tree(self, item: DownloadItem):
        if not self.tree.exists(item.item_id):
            return
        tag_map = {
            "Concluído": ("concluido",),
            "Erro": ("erro",),
            "Cancelado": ("cancelado",),
            "Baixando...": ("baixando",),
            "Processando...": ("baixando",),
        }
        tags = tag_map.get(item.status, ())
        qualidade_txt = item.qualidade
        if item.corte_inicio or item.corte_fim:
            qualidade_txt += f" [{item.corte_inicio or '0'}-{item.corte_fim or 'fim'}]"
        self.tree.item(
            item.item_id,
            values=(item.plataforma, item.titulo, qualidade_txt, item.status),
            tags=tags,
        )
        self._atualizar_contador_fila()

    # --- Execução da Fila ---
    def _definir_barra_determinada(self, percent: float):
        if self._progress_indeterminado:
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate")
            self._progress_indeterminado = False
        self.progress_bar.set(max(0.0, min(1.0, percent / 100.0)))

    def _definir_barra_indeterminada(self):
        if not self._progress_indeterminado:
            self.progress_bar.configure(mode="indeterminate")
            self.progress_bar.start()
            self._progress_indeterminado = True

    def _agendar_ui(self, fn, *args, **kwargs):
        try:
            self.after(0, lambda: fn(*args, **kwargs))
        except tk.TclError:
            pass

    def _iniciar_worker_fila(self):
        self.baixando = True
        self.cancelar_evento.clear()
        self.btn_cancelar.configure(state="normal")
        self.btn_baixar.configure(text="Adicionar e Baixar")
        self._definir_barra_determinada(0)
        threading.Thread(target=self._processar_fila, daemon=True).start()

    def cancelar_download(self):
        if not self.baixando:
            return
        self.cancelar_evento.set()
        self.btn_cancelar.configure(state="disabled")
        self.lbl_status.configure(text="Cancelando download atual...")

    def _proximo_item_pendente(self) -> DownloadItem | None:
        for iid in list(self.ordem_fila):
            item = self.fila.get(iid)
            if item and item.status == "Na fila":
                return item
        return None

    def _processar_fila(self):
        concluidos = 0
        erros = 0
        cancelado_pelo_usuario = False
        ultimo_erro_msg = ""

        while True:
            if self.cancelar_evento.is_set():
                cancelado_pelo_usuario = True
                break

            item = self._proximo_item_pendente()
            if item is None:
                break

            self.item_atual_id = item.item_id
            item.status = "Baixando..."
            self._agendar_ui(self._atualizar_linha_tree, item)
            self._agendar_ui(self._definir_barra_determinada, 0)
            self._agendar_ui(
                self.lbl_status.configure,
                text=f"[{item.plataforma}] Obtendo informações do vídeo...",
            )

            def on_title(titulo: str, _item=item):
                _item.titulo = titulo
                self._agendar_ui(self._atualizar_linha_tree, _item)

            def on_progress(percent: float, texto: str):
                self._agendar_ui(self._definir_barra_determinada, percent)
                self._agendar_ui(self.lbl_status.configure, text=texto)

            def on_postprocess(msg: str, _item=item):
                _item.status = "Processando..."
                self._agendar_ui(self._atualizar_linha_tree, _item)
                self._agendar_ui(self._definir_barra_indeterminada)
                self._agendar_ui(self.lbl_status.configure, text=msg)

            try:
                titulo, arquivo_final = executar_download(
                    item=item,
                    env=self.env,
                    cancelar_evento=self.cancelar_evento,
                    on_title=on_title,
                    on_progress=on_progress,
                    on_postprocess=on_postprocess,
                )
                if titulo:
                    item.titulo = titulo
                if arquivo_final:
                    item.arquivo_final = arquivo_final
                item.status = "Concluído"
                concluidos += 1
                self._agendar_ui(self._atualizar_linha_tree, item)
                self._agendar_ui(self._definir_barra_determinada, 100)
                self._agendar_ui(self.lbl_status.configure, text=f"Concluído: {item.titulo}")

            except DownloadCanceladoError:
                item.status = "Cancelado"
                cancelado_pelo_usuario = True
                self._agendar_ui(self._atualizar_linha_tree, item)
                break

            except Exception as e:
                item.status = "Erro"
                item.erro = str(e)
                ultimo_erro_msg = item.erro
                erros += 1
                self._agendar_ui(self._atualizar_linha_tree, item)
                self._agendar_ui(self.lbl_status.configure, text=f"Erro em [{item.plataforma}]: {item.titulo}")

            finally:
                self.item_atual_id = None

        self._agendar_ui(
            self._finalizar_fila,
            concluidos,
            erros,
            cancelado_pelo_usuario,
            ultimo_erro_msg,
        )

    def _finalizar_fila(
        self,
        concluidos: int,
        erros: int,
        cancelado_pelo_usuario: bool,
        ultimo_erro_msg: str,
    ):
        self.baixando = False
        self.cancelar_evento.clear()
        self.btn_cancelar.configure(state="disabled")
        self.btn_baixar.configure(text="Baixar Agora")
        self._definir_barra_determinada(0)
        self._atualizar_contador_fila()

        if cancelado_pelo_usuario:
            self.lbl_status.configure(text="Download cancelado pelo usuário.")
            return

        if erros == 0 and concluidos > 0:
            self.lbl_status.configure(text=f"Todos os {concluidos} download(s) concluídos com sucesso!")
            if concluidos == 1:
                messagebox.showinfo(
                    "Sucesso",
                    f"Download concluído com sucesso!\n\nPasta: {self.var_pasta.get().strip()}",
                )
            else:
                messagebox.showinfo(
                    "Fila Concluída",
                    f"{concluidos} vídeo(s) baixado(s) com sucesso!\n\nPasta: {self.var_pasta.get().strip()}",
                )
        elif concluidos > 0 and erros > 0:
            self.lbl_status.configure(text=f"Fila finalizada: {concluidos} concluído(s), {erros} com erro.")
            messagebox.showwarning(
                "Fila Concluída com Avisos",
                f"Concluídos: {concluidos}\nCom erro: {erros}\n\nÚltimo erro:\n{ultimo_erro_msg}",
            )
        elif erros > 0:
            self.lbl_status.configure(text="Erro ao baixar o vídeo.")
            messagebox.showerror(
                "Erro no Download",
                f"Não foi possível concluir o download:\n\n{ultimo_erro_msg}",
            )

    def _ao_fechar(self):
        if self.baixando:
            if not messagebox.askyesno(
                "Download em andamento",
                "Há um download em execução. Deseja cancelar e fechar o aplicativo?",
            ):
                return
            self.cancelar_evento.set()
        self._persistir_config()
        self.destroy()


def main():
    app = VideoDownloaderApp()
    app.mainloop()
