# Video Downloader (YouTube, X, TikTok e mais)

Aplicação desktop moderna em **Python + CustomTkinter** para baixar vídeos e áudios do **YouTube, X (Twitter), TikTok, Instagram** e mais de 1.000 sites suportados pelo **yt-dlp** — pronta para ser distribuída como **executável standalone (`.exe`) para Windows** com **FFmpeg**, **Deno (runtime JS)** e **yt-dlp atualizável** já embutidos.

---

## Funcionalidades
- **Executável pronto para leigos:** o script `build_exe.py` empacota o aplicativo + `yt-dlp.exe` + `ffmpeg.exe` + `ffprobe.exe` + `deno.exe` em uma única pasta portátil (`dist/VideoDownloader/`) e inclui `installer.iss` para gerar o instalador `VideoDownloader-Setup.exe`.
- **Atualização do motor em 1 clique:** botão **Atualizar motor** dentro do app executa `yt-dlp.exe -U` (salvando a versão atualizada em `%LOCALAPPDATA%\VideoDownloader\bin`), sem precisar reinstalar o programa.
- **Interface moderna (CustomTkinter):** tema **Escuro / Claro / Sistema**, layout limpo e intuitivo.
- **Pré-visualização do vídeo:** botão **Prévia** exibe miniatura (thumbnail), título, canal, duração e resolução máxima antes de baixar.
- **Múltiplas plataformas:** YouTube, X (Twitter), TikTok, Instagram, Reddit, Twitch, Facebook, Vimeo e +1.000 sites com detecção automática pela URL.
- **Presets de qualidade e somente áudio:** *Melhor disponível*, *4K (2160p)*, *2K (1440p)*, *Full HD (1080p)*, *HD (720p)*, *SD (480p)*, *Baixa (360p)*, *Somente Áudio (MP3)* e *Somente Áudio (M4A)*.
- **Recorte de trecho (Início → Fim):** baixe apenas o trecho desejado (ex.: `01:15` até `02:30`).
- **Legendas e organização automática:** opção para embutir legendas (`PT/EN`) e organizar em subpastas por site (`Downloads/YouTube`, `Downloads/TikTok`, etc.).
- **Cookies (Opera GX, Chrome, Edge, Firefox, Brave, Vivaldi ou `cookies.txt`):** suporte a conteúdos que exigem login.
- **Fila de downloads completa:** enfileirar vários links, cancelar instantaneamente, tentar novamente, ver detalhes do erro, **Abrir vídeo** direto ou **Mostrar na pasta** no Explorer.

---

## Estrutura do Projeto
- `script_download_youtube.py` — ponto de entrada da aplicação.
- `downloader/config.py` — presets, detecção de plataformas, caminhos (dev vs `.exe`) e persistência de preferências.
- `downloader/engine.py` — motor baseado em `yt-dlp` com suporte a binários embutidos, prévia, recorte, legendas, cancelamento limpo e auto-atualização.
- `downloader/ui.py` — interface gráfica em CustomTkinter.
- `build_exe.py` — gerador automatizado do executável standalone (`.exe`) e pacote `.zip` portátil.
- `installer.iss` — script do Inno Setup 6 para gerar o instalador `VideoDownloader-Setup.exe`.

---

## Executando em modo desenvolvimento

```bash
git clone https://github.com/fernandorita04/yt-video-downloader.git
cd yt-video-downloader
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python script_download_youtube.py
```

Ou no Windows dê dois cliques em `Rodar.bat`.

---

## Gerando o Executável Standalone (`.exe`) para usuários comuns

Instale as dependências de build (inclui PyInstaller):
```bash
pip install -r requirements-build.txt
```

Gere o executável (baixa automaticamente `yt-dlp.exe` e `deno.exe`, copia `ffmpeg.exe`/`ffprobe.exe` e compila `dist/VideoDownloader/VideoDownloader.exe`):
```bash
python build_exe.py --zip
```

O resultado fica pronto em:
- `dist/VideoDownloader/VideoDownloader.exe` (pasta standalone pronta para rodar em qualquer Windows 64-bit, sem precisar instalar Python, FFmpeg ou Node.js)
- `dist/VideoDownloader-2.0.0-Portable-win64.zip` (arquivo `.zip` pronto para compartilhar)
- Se o [Inno Setup 6](https://jrsoftware.org/isinfo.php) estiver instalado, também gera automaticamente `dist/VideoDownloader-Setup-2.0.0.exe`.
