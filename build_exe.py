"""Script automatizado para gerar o executável standalone do Video Downloader.

O que este script faz:
1. Gera o ícone do aplicativo (assets/app.ico) com Pillow.
2. Prepara os binários externos em build_assets/bin/:
   - yt-dlp.exe (oficial standalone, atualizável em 1 clique pelo próprio app)
   - deno.exe (runtime JS oficial para YouTube EJS, sem precisar instalar Node.js)
   - ffmpeg.exe e ffprobe.exe (copiados do sistema / C:\\ffmpeg\\bin)
3. Compila a aplicação com PyInstaller (--onedir --windowed).
4. Copia a pasta bin/ para dist/VideoDownloader/bin/.
5. Gera opcionalmente um .zip portátil (--zip) e, se o Inno Setup (ISCC.exe)
   estiver instalado, gera também o instalador VideoDownloader-Setup.exe.
"""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen
import zipfile

from PIL import Image, ImageDraw

from downloader.config import APP_NAME, APP_VERSION


ROOT = Path(__file__).resolve().parent
ASSETS_DIR = ROOT / "assets"
BUILD_BIN_DIR = ROOT / "build_assets" / "bin"
DIST_APP_DIR = ROOT / "dist" / APP_NAME

YTDLP_EXE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
DENO_ZIP_URL = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"


def gerar_icone(destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Fundo arredondado azul moderno
    draw.rounded_rectangle([(12, 12), (size - 12, size - 12)], radius=56, fill=(0, 120, 212, 255))

    # Seta de download branca
    draw.rounded_rectangle([(108, 52), (148, 146)], radius=12, fill=(255, 255, 255, 255))
    draw.polygon([(70, 130), (186, 130), (128, 192)], fill=(255, 255, 255, 255))
    draw.rounded_rectangle([(62, 198), (194, 218)], radius=10, fill=(255, 255, 255, 255))

    img.save(destino, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return destino


def baixar_arquivo(url: str, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    print(f"Baixando {url} ...")
    req = Request(url, headers={"User-Agent": "VideoDownloader-Builder/2.0"})
    with urlopen(req, timeout=120) as resp, open(destino, "wb") as f:
        shutil.copyfileobj(resp, f)
    print(f"Salvo em {destino} ({destino.stat().st_size / (1024 * 1024):.1f} MB)")


def preparar_binarios(forcar_download: bool = False) -> None:
    BUILD_BIN_DIR.mkdir(parents=True, exist_ok=True)

    # 1. yt-dlp.exe standalone
    ytdlp_dest = BUILD_BIN_DIR / "yt-dlp.exe"
    if forcar_download or not ytdlp_dest.is_file():
        baixar_arquivo(YTDLP_EXE_URL, ytdlp_dest)
    else:
        print(f"[OK] yt-dlp.exe já em cache: {ytdlp_dest}")

    # 2. deno.exe (runtime JS embutido para YouTube)
    deno_dest = BUILD_BIN_DIR / "deno.exe"
    if forcar_download or not deno_dest.is_file():
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "deno.zip"
            baixar_arquivo(DENO_ZIP_URL, zip_path)
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extract("deno.exe", BUILD_BIN_DIR)
        print(f"[OK] deno.exe extraído: {deno_dest} ({deno_dest.stat().st_size / (1024 * 1024):.1f} MB)")
    else:
        print(f"[OK] deno.exe já em cache: {deno_dest}")

    # 3. ffmpeg.exe e ffprobe.exe
    ffmpeg_src = shutil.which("ffmpeg")
    if not ffmpeg_src and Path(r"C:\ffmpeg\bin\ffmpeg.exe").is_file():
        ffmpeg_src = r"C:\ffmpeg\bin\ffmpeg.exe"
    if not ffmpeg_src:
        raise FileNotFoundError(
            "ffmpeg.exe não encontrado no PATH nem em C:\\ffmpeg\\bin\\ffmpeg.exe. "
            "Instale o FFmpeg antes de gerar o executável."
        )

    ffmpeg_dir = Path(ffmpeg_src).parent
    for nome in ("ffmpeg.exe", "ffprobe.exe"):
        src = ffmpeg_dir / nome
        dst = BUILD_BIN_DIR / nome
        if src.is_file() and (forcar_download or not dst.is_file()):
            print(f"Copiando {src} -> {dst} ...")
            shutil.copy2(src, dst)
        elif dst.is_file():
            print(f"[OK] {nome} já em cache: {dst}")


def rodar_pyinstaller(icon_path: Path) -> None:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--name",
        APP_NAME,
        "--icon",
        str(icon_path),
        "--add-data",
        f"{icon_path};assets",
        "--collect-all",
        "customtkinter",
        "--exclude-module",
        "yt_dlp",
        str(ROOT / "script_download_youtube.py"),
    ]
    print("Executando PyInstaller:", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)


def copiar_binarios_para_dist() -> None:
    dist_bin = DIST_APP_DIR / "bin"
    dist_bin.mkdir(parents=True, exist_ok=True)
    for arquivo in BUILD_BIN_DIR.glob("*.exe"):
        destino = dist_bin / arquivo.name
        print(f"Empacotando {arquivo.name} -> {destino}")
        shutil.copy2(arquivo, destino)


def gerar_zip_portatil() -> Path:
    zip_base = ROOT / "dist" / f"{APP_NAME}-{APP_VERSION}-Portable-win64"
    arquivo_zip = Path(shutil.make_archive(str(zip_base), "zip", ROOT / "dist", APP_NAME))
    print(f"[OK] Pacote portátil criado: {arquivo_zip} ({arquivo_zip.stat().st_size / (1024 * 1024):.1f} MB)")
    return arquivo_zip


def compilar_instalador_inno() -> None:
    iss = ROOT / "installer.iss"
    iscc = shutil.which("ISCC") or shutil.which("iscc")
    if not iscc:
        for candidato in (
            Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
            Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        ):
            if candidato.is_file():
                iscc = str(candidato)
                break
    if iscc and iss.is_file():
        print(f"Compilando instalador com Inno Setup ({iscc})...")
        subprocess.run([iscc, str(iss)], cwd=ROOT, check=True)
    else:
        print(
            "[INFO] Inno Setup (ISCC.exe) não encontrado — pulando geração do instalador .exe. "
            "Instale o Inno Setup 6 e compile installer.iss se desejar um instalador clássico."
        )


def main():
    parser = argparse.ArgumentParser(description="Gera o executável standalone do Video Downloader.")
    parser.add_argument("--force-download", action="store_true", help="Baixa novamente yt-dlp.exe e deno.exe.")
    parser.add_argument("--download-only", action="store_true", help="Apenas baixa/prepara os binários em build_assets/bin/.")
    parser.add_argument("--zip", action="store_true", help="Gera também um arquivo .zip portátil em dist/.")
    parser.add_argument("--skip-installer", action="store_true", help="Não tenta compilar installer.iss.")
    args = parser.parse_args()

    icon_path = gerar_icone(ASSETS_DIR / "app.ico")
    preparar_binarios(forcar_download=args.force_download)
    if args.download_only:
        print("Binários preparados com sucesso em:", BUILD_BIN_DIR)
        return

    rodar_pyinstaller(icon_path)
    copiar_binarios_para_dist()

    if args.zip:
        gerar_zip_portatil()
    if not args.skip_installer:
        compilar_instalador_inno()

    print(f"\nBuild concluído! Executável pronto em: {DIST_APP_DIR / (APP_NAME + '.exe')}")


if __name__ == "__main__":
    main()
