from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from urllib.parse import urlparse


APP_NAME = "VideoDownloader"
APP_TITLE = "Video Downloader"
APP_VERSION = "2.0.0"

QUALIDADE_PRESETS: dict[str, dict] = {
    "Melhor disponível (Vídeo + Áudio)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "4K (2160p)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res:2160", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "2K (1440p)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res:1440", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "Full HD (1080p)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res:1080", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "HD (720p)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res:720", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "SD (480p)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res:480", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "Baixa (360p)": {
        "format": "bestvideo+bestaudio/best",
        "format_sort": ["res:360", "fps", "ext:mp4:m4a", "vcodec:h264"],
        "merge_output_format": "mp4",
        "audio_only": False,
    },
    "Somente Áudio (MP3)": {
        "format": "bestaudio/best",
        "audio_format": "mp3",
        "audio_quality": "192K",
        "audio_only": True,
    },
    "Somente Áudio (M4A)": {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "audio_format": "m4a",
        "audio_quality": "0",
        "audio_only": True,
    },
}

NAVEGADORES_COOKIES: dict[str, str | None] = {
    "Nenhum (padrão)": None,
    "Opera GX": "opera_gx",
    "Opera": "opera",
    "Chrome": "chrome",
    "Edge": "edge",
    "Firefox": "firefox",
    "Brave": "brave",
    "Vivaldi": "vivaldi",
    "Arquivo cookies.txt...": "cookiefile",
}

TEMAS_UI: dict[str, str] = {
    "Sistema": "System",
    "Escuro": "Dark",
    "Claro": "Light",
}

PLATAFORMAS = (
    (("youtube.com", "youtu.be", "music.youtube.com"), "YouTube"),
    (("x.com", "twitter.com", "mobile.twitter.com", "t.co"), "X (Twitter)"),
    (("tiktok.com", "vm.tiktok.com", "vt.tiktok.com"), "TikTok"),
    (("instagram.com", "instagr.am"), "Instagram"),
    (("reddit.com", "redd.it"), "Reddit"),
    (("twitch.tv", "clips.twitch.tv"), "Twitch"),
    (("facebook.com", "fb.watch"), "Facebook"),
    (("vimeo.com",), "Vimeo"),
)

_TEMPO_RE = re.compile(r"^\d{1,3}(:\d{1,2}){0,2}$")


@dataclass
class DownloadItem:
    item_id: str
    url: str
    plataforma: str
    qualidade: str
    pasta_destino: Path
    navegador_cookies: str | None = None
    cookiefile: str = ""
    baixar_playlist: bool = False
    baixar_legendas: bool = False
    subpasta_plataforma: bool = False
    corte_inicio: str = ""
    corte_fim: str = ""
    titulo: str = ""
    status: str = "Na fila"
    erro: str = ""
    arquivo_final: str = ""
    extra: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.titulo:
            self.titulo = self.url

    @property
    def pasta_efetiva(self) -> Path:
        if self.subpasta_plataforma and self.plataforma:
            nome_seguro = re.sub(r'[<>:"/\\|?*]', "", self.plataforma).strip()
            if nome_seguro:
                return self.pasta_destino / nome_seguro
        return self.pasta_destino


@dataclass
class VideoPreview:
    url: str
    titulo: str
    plataforma: str
    canal: str = ""
    duracao: int | None = None
    thumbnail_url: str = ""
    thumbnail_bytes: bytes | None = None
    resolucao_max: str = ""


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_app_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_bundled_bin_dirs() -> list[Path]:
    dirs: list[Path] = []
    app_bin = get_app_dir() / "bin"
    dirs.append(app_bin)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        meipass_bin = Path(meipass) / "bin"
        if meipass_bin not in dirs:
            dirs.append(meipass_bin)
    return dirs


def get_user_data_dir() -> Path:
    if is_frozen():
        if sys.platform in ("win32", "cygwin"):
            base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support"
        else:
            base = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
        pasta = base / APP_NAME
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta
    return get_app_dir()


def get_user_bin_dir() -> Path:
    pasta = get_user_data_dir() / "bin"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def get_config_path() -> Path:
    return get_user_data_dir() / "config.json"


def formatar_tamanho(bytes_val) -> str:
    if not bytes_val:
        return ""
    try:
        valor = float(bytes_val)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(valor) or valor <= 0:
        return ""
    for unit in ("B", "KB", "MB", "GB"):
        if valor < 1024:
            return f"{valor:.1f} {unit}"
        valor /= 1024
    return f"{valor:.1f} TB"


def formatar_tempo(segundos) -> str:
    if segundos is None:
        return "--:--"
    try:
        valor = float(segundos)
    except (TypeError, ValueError):
        return "--:--"
    if not math.isfinite(valor) or valor <= 0:
        return "--:--"
    m, s = divmod(int(valor), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def normalizar_url(url: str) -> str:
    limpa = url.strip()
    if limpa and not limpa.startswith(("http://", "https://")) and "." in limpa:
        limpa = f"https://{limpa}"
    return limpa


def detectar_plataforma(url: str) -> str:
    limpa = normalizar_url(url)
    if not limpa:
        return ""
    parsed = urlparse(limpa)
    host = (parsed.netloc or "").lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host:
        return ""
    for dominios, nome in PLATAFORMAS:
        if any(host == dom or host.endswith(f".{dom}") for dom in dominios):
            return nome
    return "Outro site"


def validar_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and "." in parsed.netloc


def validar_tempo_corte(texto: str) -> bool:
    limpo = texto.strip()
    if not limpo:
        return True
    if not _TEMPO_RE.match(limpo):
        return False
    partes = [int(p) for p in limpo.split(":")]
    if len(partes) >= 2 and partes[-1] >= 60:
        return False
    if len(partes) == 3 and partes[1] >= 60:
        return False
    return True


def tempo_para_segundos(texto: str) -> int | None:
    limpo = texto.strip()
    if not limpo or not validar_tempo_corte(limpo):
        return None
    partes = [int(p) for p in limpo.split(":")]
    total = 0
    for parte in partes:
        total = total * 60 + parte
    return total


def obter_diretorio_opera_gx() -> Path:
    if sys.platform in ("win32", "cygwin"):
        appdata = Path(os.path.expandvars("%APPDATA%"))
        candidatos = [
            appdata / "Opera Software" / "Opera GX Stable",
            appdata / "Opera Software" / "Opera GX",
        ]
        for caminho in candidatos:
            if caminho.exists():
                return caminho
        return candidatos[0]
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "com.operasoftware.OperaGX"
    return Path.home() / ".config" / "opera-gx"


def carregar_config(config_path: Path | None = None) -> dict:
    path = config_path or get_config_path()
    padrao = {
        "pasta_destino": str(Path.home() / "Downloads"),
        "qualidade": "Melhor disponível (Vídeo + Áudio)",
        "navegador_cookies": "Nenhum (padrão)",
        "cookiefile": "",
        "baixar_playlist": False,
        "baixar_legendas": False,
        "subpasta_plataforma": False,
        "tema": "Escuro",
    }
    if not path.exists():
        return padrao
    try:
        dados = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(dados, dict):
            padrao.update(dados)
    except Exception:
        pass
    return padrao


def salvar_config(dados: dict, config_path: Path | None = None) -> None:
    path = config_path or get_config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def abrir_pasta_no_sistema(caminho: Path) -> None:
    caminho.mkdir(parents=True, exist_ok=True)
    sistema = platform.system()
    if sistema == "Windows":
        os.startfile(str(caminho))  # type: ignore[attr-defined]
    elif sistema == "Darwin":
        subprocess.Popen(["open", str(caminho)])
    else:
        subprocess.Popen(["xdg-open", str(caminho)])


def abrir_arquivo_no_sistema(caminho: Path) -> None:
    sistema = platform.system()
    if sistema == "Windows":
        os.startfile(str(caminho))  # type: ignore[attr-defined]
    elif sistema == "Darwin":
        subprocess.Popen(["open", str(caminho)])
    else:
        subprocess.Popen(["xdg-open", str(caminho)])


def revelar_arquivo_no_explorer(caminho: Path) -> None:
    sistema = platform.system()
    if sistema == "Windows" and caminho.exists():
        subprocess.Popen(["explorer", "/select,", str(caminho)])
    elif sistema == "Darwin" and caminho.exists():
        subprocess.Popen(["open", "-R", str(caminho)])
    else:
        abrir_pasta_no_sistema(caminho.parent if caminho.exists() else caminho)
