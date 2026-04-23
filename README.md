Package the app: uv run pyinstaller --onefile --console --name "yt-down" --icon "icon.ico" --collect-all textual --collect-all yt_dlp main.py
# yt-down 🎬

A modern, GUI-like TUI YouTube downloader built with **Textual**, **yt-dlp**, and **FFmpeg**.

```
 ██╗   ██╗████████╗      ██████╗  ██████╗ ██╗    ██╗███╗   ██╗
 ╚██╗ ██╔╝╚══██╔══╝      ██╔══██╗██╔═══██╗██║    ██║████╗  ██║
  ╚████╔╝    ██║   █████╗██║  ██║██║   ██║██║ █╗ ██║██╔██╗ ██║
   ╚██╔╝     ██║   ╚════╝██║  ██║██║   ██║██║███╗██║██║╚██╗██║
    ██║       ██║         ██████╔╝╚██████╔╝╚███╔███╔╝██║ ╚████║
    ╚═╝       ╚═╝         ╚═════╝  ╚═════╝  ╚══╝╚══╝ ╚═╝  ╚═══╝
```

---

## Features

- 🎬 Download YouTube videos (mp4) at any resolution
- 🎵 Extract audio only (MP3, M4A, Opus, FLAC)
- 📊 Full format table — pick exact codec, resolution, bitrate
- ⬇️ Real-time download progress bar with speed & ETA
- 🔧 Auto-downloads FFmpeg on first run (no manual setup)
- 📜 Download history (last 50 entries)
- 🎯 Works with: regular videos, Shorts, playlists, and more

---

## Requirements

- **Python 3.11+**
- **Windows x64** (FFmpeg auto-download is Windows-only; on macOS/Linux, install ffmpeg manually and it will be found on PATH)
- **uv** package manager → https://docs.astral.sh/uv/

---

## Setup & Run (Development)

### 1. Install uv

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Install dependencies & run

```bash
# Clone or copy main.py + pyproject.toml into a folder, then:
uv sync
uv run main.py
```

Or with the script shortcut:

```bash
uv run yt-down
```

---

## Package as a Single `.exe` (Windows)

### 1. Install dev dependencies

```bash
uv sync --group dev
```

### 2. Bundle with PyInstaller

```bash
uv run pyinstaller \
  --onefile \
  --console \
  --name "yt-down" \
  --icon "icon.ico" \
  --collect-all textual \
  --collect-all yt_dlp \
  main.py
```

> **No icon?** Drop any `.ico` file next to `main.py` and name it `icon.ico`,
> or remove `--icon "icon.ico"` from the command.

The finished executable will be at:

```
dist/yt-down.exe
```

Copy `dist/yt-down.exe` anywhere — it's fully self-contained.
On first launch it will download FFmpeg automatically into `~/.yt-down/bin/`.

### Quick one-liner (copy-paste ready)

```powershell
uv sync --group dev && uv run pyinstaller --onefile --console --name yt-down --collect-all textual --collect-all yt_dlp main.py
```

---

## Usage

1. Launch the app (double-click `yt-down.exe` or `uv run main.py`)
2. **First run only:** FFmpeg download screen appears — click **Install Dependencies**
3. Paste any YouTube URL and press **Enter** or click **FETCH INFO & FORMATS**
4. Browse available formats in the table, choose Video or Audio mode, pick quality
5. Click **⬇ DOWNLOAD** and watch the progress bar
6. Files are saved to `~/Downloads/yt-down/`

### Keyboard Shortcuts

| Key      | Action        |
|----------|---------------|
| `Enter`  | Submit URL    |
| `Ctrl+H` | View history  |
| `Ctrl+Q` | Quit          |
| `Escape` | Go back       |

---

## File Locations

| Path                        | Purpose                     |
|-----------------------------|-----------------------------|
| `~/.yt-down/bin/`           | FFmpeg & ffprobe binaries   |
| `~/.yt-down/history.csv`    | Download history            |
| `~/Downloads/yt-down/`      | Downloaded files            |

---

## macOS / Linux Notes

FFmpeg auto-download only targets Windows. On other platforms, install ffmpeg via your package manager:

```bash
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt install ffmpeg
```

The app will find `ffmpeg` on your `PATH` automatically via yt-dlp.

---

## Troubleshooting

**"Failed to fetch" error** — check your internet connection or try a different URL.

**Download stuck at 0%** — FFmpeg binaries may be missing. Delete `~/.yt-down/bin/` and restart the app to re-trigger setup.

**PyInstaller build fails** — make sure you ran `uv sync --group dev` first.
