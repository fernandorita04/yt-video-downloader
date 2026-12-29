from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from typing import Callable
from urllib.request import Request, urlopen

from .config import (
    DownloadItem,
    QUALIDADE_PRESETS,
    VideoPreview,
    detectar_plataforma,
    formatar_tamanho,
    formatar_tempo,
    get_app_dir,
    get_bundled_bin_dirs,
    get_user_bin_dir,
    is_frozen,
    obter_diretorio_opera_gx,
)


CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

PROGRESS_TEMPLATE_DL = (
    "download:PROG|%(progress.status)s|%(progress.downloaded_bytes)s|"
    "%(progress.total_bytes)s|%(progress.total_bytes_estimate)s|"
    "%(progress.speed)s|%(progress.eta)s|%(progress.fragment_index)s|"
    "%(progress.fragment_count)s|%(info.title)s|%(info.vcodec)s|%(info.acodec)s"
)
PROGRESS_TEMPLATE_PP = "postprocess:PP|%(progress.status)s|%(progress.postprocessor)s"


class DownloadCanceladoError(Exception):
    """Disparada quando o usuário cancela o download atual."""


@dataclass
class EngineEnvironment:
    ytdlp_cmd: list[str]
    ytdlp_is_standalone_exe: bool
    ytdlp_version: str
    ffmpeg_path: str | None
    js_runtimes: dict[str, str]
    js_status: str


def _run_hidden(cmd: list[str], timeout: int = 15) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def _find_in_bundled(nome_exe: str) -> str | None:
    for pasta in get_bundled_bin_dirs():
        candidato = pasta / nome_exe
        if candidato.is_file():
            return str(candidato)
    return None


def localizar_ffmpeg() -> str | None:
    exe_name = "ffmpeg.exe" if sys.platform in ("win32", "cygwin") else "ffmpeg"
    embutido = _find_in_bundled(exe_name)
    if embutido:
        return embutido
    no_path = shutil.which("ffmpeg")
    if no_path:
        return no_path
    if sys.platform in ("win32", "cygwin"):
        for fallback in (Path(r"C:\ffmpeg\bin\ffmpeg.exe"),):
            if fallback.is_file():
                return str(fallback)
    return None


def localizar_js_runtimes() -> dict[str, str]:
    """Localiza runtimes JS disponíveis (priorizando binários embutidos)."""
    encontrados: dict[str, str] = {}
    is_win = sys.platform in ("win32", "cygwin")
    home = Path.home()
    local_appdata = Path(os.path.expandvars("%LOCALAPPDATA%"))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    program_files_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))

    specs = (
        ("deno", "deno.exe" if is_win else "deno", [home / ".deno" / "bin" / "deno.exe"]),
        (
            "node",
            "node.exe" if is_win else "node",
            [
                program_files / "nodejs" / "node.exe",
                program_files_x86 / "nodejs" / "node.exe",
                local_appdata / "Programs" / "nodejs" / "node.exe",
            ],
        ),
        ("bun", "bun.exe" if is_win else "bun", [home / ".bun" / "bin" / "bun.exe"]),
        ("quickjs", "qjs.exe" if is_win else "qjs", []),
    )

    for chave, exe_name, extras in specs:
        embutido = _find_in_bundled(exe_name)
        if embutido:
            encontrados[chave] = embutido
            continue
        no_path = shutil.which(exe_name if is_win else chave)
        if no_path:
            encontrados[chave] = no_path
            continue
        for caminho in extras:
            if caminho.is_file():
                encontrados[chave] = str(caminho)
                break

    return encontrados


def localizar_ytdlp() -> tuple[list[str], bool]:
    """Retorna (comando_base, eh_exe_standalone_atualizavel)."""
    is_win = sys.platform in ("win32", "cygwin")
    exe_name = "yt-dlp.exe" if is_win else "yt-dlp"

    # 1. Cópia atualizável no diretório do usuário (%LOCALAPPDATA%\VideoDownloader\bin)
    user_exe = get_user_bin_dir() / exe_name
    if user_exe.is_file():
        return ([str(user_exe)], True)

    # 2. Binário embutido ao lado do executável (dist/VideoDownloader/bin/yt-dlp.exe)
    embutido = _find_in_bundled(exe_name)
    if embutido:
        return ([embutido], True)

    # 3. Ambiente de desenvolvimento: venv/Scripts/yt-dlp.exe ou python -m yt_dlp
    if not is_frozen():
        venv_exe = get_app_dir() / "venv" / ("Scripts" if is_win else "bin") / exe_name
        if venv_exe.is_file():
            return ([str(venv_exe)], False)
        return ([sys.executable, "-m", "yt_dlp"], False)

    # 4. Fallback no PATH do sistema
    no_path = shutil.which("yt-dlp")
    if no_path:
        return ([no_path], False)

    return ([exe_name], False)


def obter_versao_ytdlp(cmd_base: list[str]) -> str:
    try:
        res = _run_hidden([*cmd_base, "--version"], timeout=10)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return "desconhecida"


def _resumir_js(js_runtimes: dict[str, str]) -> str:
    for nome in ("deno", "node", "bun", "quickjs"):
        caminho = js_runtimes.get(nome)
        if not caminho:
            continue
        flag = "--version" if nome != "quickjs" else "-h"
        try:
            res = _run_hidden([caminho, flag], timeout=5)
            texto = (res.stdout or res.stderr or "").strip().splitlines()
            primeira = texto[0] if texto else ""
            if nome == "deno" and "deno" in primeira.lower():
                versao = primeira.split()[1] if len(primeira.split()) > 1 else ""
                return f"deno {versao}".strip()
            if nome == "node" and primeira.startswith("v"):
                return f"node {primeira[1:]}"
            if nome == "bun" and primeira:
                return f"bun {primeira}"
            return f"{nome} (OK)"
        except Exception:
            return f"{nome} (OK)"
    return "Não encontrado"


def inspecionar_ambiente() -> EngineEnvironment:
    ytdlp_cmd, is_standalone = localizar_ytdlp()
    versao = obter_versao_ytdlp(ytdlp_cmd)
    ffmpeg_path = localizar_ffmpeg()
    js_runtimes = localizar_js_runtimes()
    js_status = _resumir_js(js_runtimes)
    return EngineEnvironment(
        ytdlp_cmd=ytdlp_cmd,
        ytdlp_is_standalone_exe=is_standalone,
        ytdlp_version=versao,
        ffmpeg_path=ffmpeg_path,
        js_runtimes=js_runtimes,
        js_status=js_status,
    )


def _resolver_args_cookies(navegador_cookies: str | None, cookiefile: str = "") -> list[str]:
    if not navegador_cookies:
        return []
    if navegador_cookies == "cookiefile":
        caminho = cookiefile.strip()
        return ["--cookies", caminho] if caminho else []
    if navegador_cookies == "opera_gx":
        return ["--cookies-from-browser", f"opera:{obter_diretorio_opera_gx()}"]
    return ["--cookies-from-browser", navegador_cookies]


def construir_comando_download(item: DownloadItem, env: EngineEnvironment) -> list[str]:
    preset = QUALIDADE_PRESETS.get(
        item.qualidade,
        QUALIDADE_PRESETS["Melhor disponível (Vídeo + Áudio)"],
    )

    pasta_saida = item.pasta_efetiva
    pasta_saida.mkdir(parents=True, exist_ok=True)
    outtmpl = str(pasta_saida / "%(title).100B [%(id)s].%(ext)s")

    cmd: list[str] = [
        *env.ytdlp_cmd,
        "--newline",
        "--no-color",
        "--encoding",
        "utf-8",
        "--windows-filenames",
        "--no-simulate",
        "--print",
        "before_dl:TITLE|%(title)s",
        "--print",
        "after_move:FINALPATH|%(filepath)s",
        "--progress-template",
        PROGRESS_TEMPLATE_DL,
        "--progress-template",
        PROGRESS_TEMPLATE_PP,
        "-o",
        outtmpl,
        "-f",
        preset["format"],
    ]

    if env.ffmpeg_path:
        cmd.extend(["--ffmpeg-location", str(Path(env.ffmpeg_path).parent)])

    for nome_rt, caminho_rt in env.js_runtimes.items():
        cmd.extend(["--js-runtimes", f"{nome_rt}:{caminho_rt}"])
    cmd.extend(["--remote-components", "ejs:github"])

    if preset.get("audio_only"):
        cmd.extend(
            [
                "-x",
                "--audio-format",
                preset["audio_format"],
                "--audio-quality",
                preset["audio_quality"],
            ]
        )
    else:
        if "format_sort" in preset:
            cmd.extend(["-S", ",".join(preset["format_sort"])])
        if "merge_output_format" in preset:
            cmd.extend(["--merge-output-format", preset["merge_output_format"]])
        if item.baixar_legendas:
            cmd.extend(
                [
                    "--write-subs",
                    "--write-auto-subs",
                    "--sub-langs",
                    "pt,pt-BR,pt-PT,en",
                    "--embed-subs",
                ]
            )

    if item.baixar_playlist:
        cmd.append("--yes-playlist")
    else:
        cmd.append("--no-playlist")

    inicio = item.corte_inicio.strip()
    fim = item.corte_fim.strip()
    if inicio or fim:
        sec_inicio = inicio or "0"
        sec_fim = fim or "inf"
        cmd.extend(["--download-sections", f"*{sec_inicio}-{sec_fim}", "--force-keyframes-at-cuts"])

    cmd.extend(_resolver_args_cookies(item.navegador_cookies, item.cookiefile))
    cmd.append(item.url)
    return cmd


def _encerrar_arvore_processo(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if sys.platform in ("win32", "cygwin"):
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                creationflags=CREATE_NO_WINDOW,
                timeout=10,
            )
        else:
            proc.terminate()
            proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _parse_float(valor: str) -> float:
    if not valor or valor in ("NA", "None", "null"):
        return 0.0
    try:
        return float(valor)
    except ValueError:
        return 0.0


def _formatar_erro_engine(
    erros: list[str],
    avisos: list[str],
    item: DownloadItem,
    returncode: int,
) -> str:
    msg_principal = "\n".join(erros[-4:]) if erros else f"O motor yt-dlp retornou código {returncode}."
    ultimos_avisos = avisos[-5:]
    texto_completo = f"{msg_principal} {' '.join(ultimos_avisos)}".lower()
    dicas: list[str] = []

    if "ffmpeg" in texto_completo or "ffprobe" in texto_completo:
        dicas.append("Verifique se o FFmpeg está disponível (pasta bin/ ou PATH do sistema).")
    if any(k in texto_completo for k in ("javascript runtime", "n challenge", "ejs")):
        dicas.append(
            "Para o YouTube, clique em 'Atualizar motor' ou verifique se Deno/Node.js 22+ está disponível."
        )
    if any(k in texto_completo for k in ("cookie", "dpapi", "could not copy", "database is locked", "v20")):
        dicas.append(
            "No Windows, Opera GX/Chrome/Edge bloqueiam cookies enquanto abertos. "
            "Feche o navegador ou use a opção 'Arquivo cookies.txt...'."
        )
    elif any(k in texto_completo for k in ("login", "sign in", "nsfw", "age", "private", "403", "401")):
        if not item.navegador_cookies:
            dicas.append(
                "Esse conteúdo pode exigir login. Selecione 'Opera GX' ou 'Arquivo cookies.txt...' e tente novamente."
            )

    partes = [msg_principal]
    if ultimos_avisos:
        partes.append("Avisos do yt-dlp:\n- " + "\n- ".join(ultimos_avisos))
    if dicas:
        partes.append("Dica: " + " ".join(dicas))
    return "\n\n".join(partes)


def executar_download(
    item: DownloadItem,
    env: EngineEnvironment,
    cancelar_evento: threading.Event,
    on_title: Callable[[str], None] | None = None,
    on_progress: Callable[[float, str], None] | None = None,
    on_postprocess: Callable[[str], None] | None = None,
) -> tuple[str, str]:
    """Executa o download de um item via yt-dlp. Retorna (titulo_final, caminho_arquivo)."""
    cmd = construir_comando_download(item, env)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        creationflags=CREATE_NO_WINDOW,
    )

    titulo_final = item.titulo
    arquivo_final = ""
    avisos: list[str] = []
    erros: list[str] = []

    def vigia_cancelamento():
        while proc.poll() is None:
            if cancelar_evento.wait(0.15):
                _encerrar_arvore_processo(proc)
                return

    watcher = threading.Thread(target=vigia_cancelamento, daemon=True)
    watcher.start()

    try:
        assert proc.stdout is not None
        for linha_bruta in proc.stdout:
            if cancelar_evento.is_set():
                _encerrar_arvore_processo(proc)
                raise DownloadCanceladoError()

            linha = linha_bruta.strip()
            if not linha:
                continue

            if linha.startswith("TITLE|"):
                novo_titulo = linha[6:].strip()
                if novo_titulo and novo_titulo != "NA":
                    titulo_final = novo_titulo
                    if on_title:
                        on_title(novo_titulo)
                continue

            if linha.startswith("FINALPATH|"):
                caminho = linha[10:].strip()
                if caminho and caminho != "NA":
                    arquivo_final = caminho
                continue

            if linha.startswith("PROG|"):
                partes = linha.split("|", 11)
                if len(partes) >= 12:
                    (
                        _,
                        status,
                        dl_s,
                        tot_s,
                        est_s,
                        spd_s,
                        eta_s,
                        fidx_s,
                        fcnt_s,
                        t_info,
                        vcodec,
                        acodec,
                    ) = partes
                    if t_info and t_info != "NA" and titulo_final == item.url:
                        titulo_final = t_info
                        if on_title:
                            on_title(t_info)

                    if status == "downloading":
                        downloaded = _parse_float(dl_s)
                        total = _parse_float(tot_s) or _parse_float(est_s)
                        fidx = _parse_float(fidx_s)
                        fcnt = _parse_float(fcnt_s)
                        percent = 0.0
                        if total > 0:
                            percent = (downloaded / total) * 100.0
                        elif fidx > 0 and fcnt > 0:
                            percent = (fidx / fcnt) * 100.0

                        speed = _parse_float(spd_s)
                        eta = _parse_float(eta_s)
                        speed_str = f"{formatar_tamanho(speed)}/s" if speed > 0 else "Calculando..."
                        eta_str = formatar_tempo(eta)

                        tem_v = vcodec not in ("", "NA", "none", "None")
                        tem_a = acodec not in ("", "NA", "none", "None")
                        if tem_v and not tem_a:
                            etapa = "Baixando vídeo"
                        elif tem_a and not tem_v:
                            etapa = "Baixando áudio"
                        else:
                            etapa = "Baixando"

                        texto = f"[{item.plataforma}] {etapa} ({percent:.1f}%) | Vel: {speed_str} | Restante: {eta_str}"
                        if on_progress:
                            on_progress(percent, texto)
                    elif status == "finished":
                        if on_progress:
                            on_progress(100.0, f"[{item.plataforma}] Etapa de download concluída...")
                continue

            if linha.startswith("PP|"):
                partes = linha.split("|", 2)
                if len(partes) == 3:
                    _, pp_status, pp_name = partes
                    if pp_status == "started" and on_postprocess:
                        if "Audio" in pp_name:
                            msg = f"[{item.plataforma}] Extraindo/convertendo áudio com FFmpeg..."
                        elif "Merger" in pp_name:
                            msg = f"[{item.plataforma}] Mesclando vídeo e áudio com FFmpeg..."
                        elif "Sub" in pp_name:
                            msg = f"[{item.plataforma}] Embutindo legendas com FFmpeg..."
                        else:
                            msg = f"[{item.plataforma}] Finalizando arquivo ({pp_name})..."
                        on_postprocess(msg)
                continue

            if linha.startswith("WARNING:"):
                aviso = linha[8:].strip()
                if aviso and aviso not in avisos:
                    avisos.append(aviso)
            elif linha.startswith("ERROR:"):
                erros.append(linha)

        returncode = proc.wait()
        if cancelar_evento.is_set():
            raise DownloadCanceladoError()

        if returncode != 0:
            raise RuntimeError(_formatar_erro_engine(erros, avisos, item, returncode))

        return (titulo_final, arquivo_final)

    finally:
        _encerrar_arvore_processo(proc)


def buscar_previa_video(
    url: str,
    env: EngineEnvironment,
    navegador_cookies: str | None = None,
    cookiefile: str = "",
) -> VideoPreview:
    """Busca metadados rápidos (título, canal, duração, thumbnail) sem baixar o vídeo."""
    cmd: list[str] = [
        *env.ytdlp_cmd,
        "--dump-single-json",
        "--no-download",
        "--no-playlist",
        "--no-warnings",
        "--no-color",
        "--encoding",
        "utf-8",
    ]
    for nome_rt, caminho_rt in env.js_runtimes.items():
        cmd.extend(["--js-runtimes", f"{nome_rt}:{caminho_rt}"])
    cmd.extend(["--remote-components", "ejs:github"])
    cmd.extend(_resolver_args_cookies(navegador_cookies, cookiefile))
    cmd.append(url)

    res = _run_hidden(cmd, timeout=35)
    if res.returncode != 0 or not res.stdout.strip():
        err = (res.stderr or res.stdout or "Não foi possível obter informações do vídeo.").strip()
        raise RuntimeError(err)

    # Alguns logs podem preceder o JSON; pega a última linha que começa com '{'
    json_line = ""
    for linha in reversed(res.stdout.splitlines()):
        if linha.strip().startswith("{"):
            json_line = linha.strip()
            break
    if not json_line:
        raise RuntimeError("Resposta inválida ao buscar prévia do vídeo.")

    info = json.loads(json_line)
    titulo = info.get("title") or url
    canal = info.get("uploader") or info.get("channel") or info.get("creator") or ""
    duracao = info.get("duration")
    thumb_url = info.get("thumbnail") or ""
    if not thumb_url and info.get("thumbnails"):
        thumb_url = info["thumbnails"][-1].get("url") or ""

    max_res = ""
    heights = [
        min(f.get("width") or f.get("height") or 0, f.get("height") or f.get("width") or 0)
        for f in (info.get("formats") or [])
        if f.get("vcodec") not in (None, "none") and (f.get("height") or f.get("width"))
    ]
    if heights:
        max_h = max(heights)
        if max_h > 0:
            max_res = f"{max_h}p"

    thumb_bytes = None
    if thumb_url:
        try:
            req = Request(thumb_url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=10) as resp:
                thumb_bytes = resp.read()
        except Exception:
            thumb_bytes = None

    return VideoPreview(
        url=url,
        titulo=titulo,
        plataforma=detectar_plataforma(url) or info.get("extractor_key") or "Site",
        canal=canal,
        duracao=int(duracao) if isinstance(duracao, (int, float)) else None,
        thumbnail_url=thumb_url,
        thumbnail_bytes=thumb_bytes,
        resolucao_max=max_res,
    )


def atualizar_motor_ytdlp(env: EngineEnvironment) -> tuple[bool, str, EngineEnvironment]:
    """Atualiza o yt-dlp em 1 clique (standalone exe -U ou pip em modo dev)."""
    is_win = sys.platform in ("win32", "cygwin")
    exe_name = "yt-dlp.exe" if is_win else "yt-dlp"

    if env.ytdlp_is_standalone_exe:
        origem = Path(env.ytdlp_cmd[0])
        destino_usuario = get_user_bin_dir() / exe_name
        # Se o exe atual estiver na pasta de instalação (ex: Program Files), copia para %LOCALAPPDATA%
        if origem.resolve() != destino_usuario.resolve():
            try:
                destino_usuario.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origem, destino_usuario)
                alvo = destino_usuario
            except Exception as e:
                return (False, f"Não foi possível preparar cópia atualizável do yt-dlp:\n{e}", env)
        else:
            alvo = origem

        res = _run_hidden([str(alvo), "-U"], timeout=120)
        saida = (res.stdout + "\n" + res.stderr).strip()
        novo_env = inspecionar_ambiente()
        return (res.returncode == 0, saida or "Atualização concluída.", novo_env)

    # Modo desenvolvimento (pip no venv)
    if not is_frozen():
        res = _run_hidden([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"], timeout=180)
        saida = (res.stdout + "\n" + res.stderr).strip()
        novo_env = inspecionar_ambiente()
        if res.returncode == 0:
            return (True, f"yt-dlp atualizado com sucesso para {novo_env.ytdlp_version}!", novo_env)
        return (False, saida or "Erro ao atualizar via pip.", novo_env)

    return (
        False,
        "Não foi encontrado um executável yt-dlp.exe atualizável na pasta bin/.",
        env,
    )
