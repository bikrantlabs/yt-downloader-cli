"""
yt-down — A modern TUI YouTube downloader
Uses Textual for the UI, yt-dlp for downloading, and auto-manages binaries.
"""

from __future__ import annotations

import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Final, cast

# ─────────────────────────────────────────────
#  Paths
# ─────────────────────────────────────────────
APP_DIR: Final[Path] = Path.home() / ".yt-down"
BIN_DIR: Final[Path] = APP_DIR / "bin"
DOWNLOADS_DIR: Final[Path] = Path.home() / "Downloads" / "yt-down"
HISTORY_FILE: Final[Path] = APP_DIR / "history.csv"

# ─────────────────────────────────────────────
#  Dependency manifest
# ─────────────────────────────────────────────
DEPS: Final[dict[str, dict[str, object]]] = {
    "ffmpeg": {
        "url": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
        "zip_name": "ffmpeg.zip",
        "extract_mode": "subfolder",
        "bin_subpath": "ffmpeg-master-latest-win64-gpl/bin",
        "binaries": ["ffmpeg.exe", "ffprobe.exe", "ffplay.exe"],
    },
}

REQUIRED_BINARIES: Final[list[str]] = ["ffmpeg.exe", "ffprobe.exe", "ffplay.exe"]


def check_binaries() -> dict[str, bool]:
    return {name: (BIN_DIR / name).is_file() for name in REQUIRED_BINARIES}


def all_binaries_present() -> bool:
    return all(check_binaries().values())


def _download_with_callback(
    url: str,
    destination: Path,
    progress_cb=None,
) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "yt-down/2.0"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        content_length = resp.headers.get("Content-Length")
        total = (
            int(content_length) if content_length and content_length.isdigit() else None
        )
        downloaded = 0
        chunk_size = 131_072
        with destination.open("wb") as f:
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if progress_cb and total:
                    progress_cb(downloaded, total)


def _extract_subfolder(
    zip_path: Path, subpath: str, binaries: list[str], output_dir: Path
) -> None:
    with zipfile.ZipFile(zip_path, "r") as archive:
        norm = {m.replace("\\", "/"): m for m in archive.namelist()}
        for binary in binaries:
            expected = f"{subpath}/{binary}".replace("\\", "/")
            member = norm.get(expected)
            if not member:
                raise FileNotFoundError(f"{expected} not found in zip")
            dest = output_dir / binary
            with archive.open(member) as src, dest.open("wb") as tgt:
                tgt.write(src.read())


# ─────────────────────────────────────────────
#  History helpers
# ─────────────────────────────────────────────
def _history_append(title: str, url: str, mode: str, quality: str) -> None:
    import csv
    import datetime

    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                title[:60],
                url,
                mode,
                quality,
            ]
        )


def _history_read() -> list[list[str]]:
    import csv

    if not HISTORY_FILE.exists():
        return []
    with HISTORY_FILE.open("r", encoding="utf-8") as f:
        return list(csv.reader(f))[-50:]


# ─────────────────────────────────────────────
#  Textual TUI
# ─────────────────────────────────────────────
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, ScrollableContainer, Vertical
from textual.css.query import NoMatches
from textual.message import Message
from textual.reactive import reactive
from textual.screen import Screen
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
    RichLog,
    Static,
)

# ─── CSS ──────────────────────────────────────────────────────────────────────
APP_CSS = """
/* ── Palette ── */
$bg:        #080c12;
$surface:   #0d1520;
$panel:     #111927;
$border:    #1c2d45;
$accent:    #00d4ff;
$accent2:   #ff6b35;
$success:   #00e676;
$warn:      #ffab00;
$danger:    #ff1744;
$text:      #c8d8e8;
$muted:     #3d5570;
$highlight: #162030;

Screen {
    background: $bg;
    color: $text;
    layers: base overlay;
}

Header {
    background: $surface;
    color: $accent;
    text-style: bold;
    border-bottom: tall $border;
}

Footer {
    background: $surface;
    color: $muted;
    border-top: tall $border;
}

/* ══════════════════════════════════════
   HOME SCREEN
══════════════════════════════════════ */
#splash {
    align: center middle;
    height: 100%;
    padding: 1 2;
}

#logo-box {
    width: 76;
    padding: 1 3 2 3;
    border: double $accent;
    background: $surface;
    align: center middle;
    text-align: center;
}

#logo {
    color: $accent;
    text-style: bold;
    text-align: center;
    width: 100%;
}

#tagline {
    color: $muted;
    text-align: center;
    width: 100%;
    margin-top: 1;
}

#url-input-box {
    width: 76;
    height: auto;
    padding: 1 3;
    background: $panel;
    border: round $border;
    margin-top: 1;
}

#url-label {
    color: $accent;
    text-style: bold;
    margin-bottom: 1;
}

#url-input {
    background: $highlight;
    border: tall $border;
    color: $text;
    width: 100%;
}

#url-input:focus {
    border: tall $accent;
    background: #1a2840;
}

#url-btn {
    width: 100%;
    margin-top: 1;
    background: $accent;
    color: $bg;
    text-style: bold;
    border: none;
}

#url-btn:hover {
    background: $accent2;
    color: $bg;
}

#shortcuts-box {
    width: 76;
    height: auto;
    padding: 0 3;
    margin-top: 1;
    align: center middle;
}

.shortcut-hint {
    color: $muted;
    width: auto;
    margin-right: 3;
}

/* ══════════════════════════════════════
   FORMAT PICKER
══════════════════════════════════════ */
#format-screen {
    padding: 1 2;
}

#format-title {
    color: $accent;
    text-style: bold;
    margin-bottom: 0;
    padding: 0 1;
    width: 1fr;
}

#format-header {
    height: auto;
    margin-bottom: 1;
    align: left middle;
}

#video-info-box {
    background: $panel;
    border: round $border;
    padding: 1 2;
    margin-bottom: 1;
    height: auto;
}

#video-title-label {
    color: $success;
    text-style: bold;
}

#video-meta-label {
    color: $muted;
}

#type-buttons {
    height: auto;
    margin-bottom: 1;
}

.type-btn {
    width: 22;
    height: 3;
    content-align: center middle;
    margin-right: 1;
}

.type-btn-active {
    background: $accent;
    color: $bg;
    text-style: bold;
    border: none;
}

.type-btn-inactive {
    background: $panel;
    color: $muted;
    border: tall $border;
}

#formats-table {
    height: 14;
    border: round $border;
    background: $panel;
    margin-bottom: 1;
}

DataTable {
    background: $panel;
}

DataTable > .datatable--header {
    background: $surface;
    color: $accent;
    text-style: bold;
}

DataTable > .datatable--cursor {
    background: $highlight;
    color: $accent;
}

DataTable > .datatable--even-row {
    background: $bg;
}

#quality-label {
    color: $muted;
    margin-bottom: 1;
    padding: 0 1;
}

#quality-buttons {
    height: auto;
    margin-bottom: 1;
}

.quality-btn {
    width: 14;
    margin-right: 1;
    background: $panel;
    border: tall $border;
    color: $text;
}

.quality-btn-active {
    background: $accent2;
    color: $bg;
    text-style: bold;
    border: none;
}

#format-actions {
    height: auto;
    margin-top: 1;
}

#download-btn {
    width: 42;
    height: 3;
    background: $success;
    color: $bg;
    text-style: bold;
    border: none;
    margin-right: 1;
}

#download-btn:hover {
    background: $accent;
    color: $bg;
}

#back-btn {
    width: 14;
    height: 3;
    background: $panel;
    color: $muted;
    border: tall $border;
}

/* ══════════════════════════════════════
   DOWNLOAD PROGRESS
══════════════════════════════════════ */
#progress-screen {
    padding: 2 4;
    align: center top;
}

#progress-box {
    width: 82;
    background: $panel;
    border: round $border;
    padding: 2 3;
    margin-top: 1;
}

#dl-title {
    color: $accent;
    text-style: bold;
    margin-bottom: 1;
    text-align: center;
    width: 100%;
}

#dl-video-title {
    color: $text;
    margin-bottom: 1;
    width: 100%;
    padding: 0 1;
    background: $highlight;
    border: round $border;
}

#dl-progress {
    width: 100%;
    margin-bottom: 1;
}

ProgressBar > .bar--bar {
    color: $accent;
}

ProgressBar > .bar--complete {
    color: $success;
}

ProgressBar > .bar--indeterminate {
    color: $warn;
}

#dl-stats {
    color: $muted;
    margin-bottom: 1;
    width: 100%;
    height: 1;
}

#dl-log {
    height: 10;
    border: round $border;
    background: $bg;
    margin-top: 1;
    width: 100%;
}

#dl-done-btn {
    width: 28;
    background: $success;
    color: $bg;
    text-style: bold;
    border: none;
    margin-top: 1;
    display: none;
}

#dl-cancel-btn {
    width: 16;
    background: $danger;
    color: $bg;
    text-style: bold;
    border: none;
    margin-top: 1;
    margin-right: 1;
}

/* ══════════════════════════════════════
   DEP INSTALL
══════════════════════════════════════ */
#dep-screen {
    align: center middle;
    padding: 2 4;
}

#dep-box {
    width: 78;
    background: $panel;
    border: double $warn;
    padding: 2 3;
}

#dep-title {
    color: $warn;
    text-style: bold;
    text-align: center;
    width: 100%;
    margin-bottom: 1;
}

#dep-subtitle {
    color: $muted;
    text-align: center;
    width: 100%;
    margin-bottom: 2;
}

.dep-row {
    height: 3;
    margin-bottom: 1;
    align: left middle;
}

.dep-name {
    width: 18;
    color: $text;
    content-align: left middle;
}

.dep-status {
    width: 14;
    content-align: left middle;
}

.dep-bar {
    width: 1fr;
}

#dep-log {
    height: 8;
    border: round $border;
    background: $bg;
    margin-top: 1;
    width: 100%;
}

#dep-continue-btn {
    width: 28;
    background: $success;
    color: $bg;
    text-style: bold;
    border: none;
    margin-top: 1;
    display: none;
}

#dep-install-btn {
    width: 28;
    background: $warn;
    color: $bg;
    text-style: bold;
    border: none;
    margin-top: 1;
}

/* ══════════════════════════════════════
   HISTORY
══════════════════════════════════════ */
#history-screen {
    padding: 1 2;
    height: 100%;
}

#history-title {
    color: $accent;
    text-style: bold;
    margin-bottom: 1;
}

#history-table {
    height: 1fr;
    border: round $border;
}

#history-back-btn {
    width: 14;
    background: $panel;
    color: $muted;
    border: tall $border;
    margin-top: 1;
}

/* ══════════════════════════════════════
   FETCHING
══════════════════════════════════════ */
#fetch-box {
    width: 60;
    padding: 2 3;
    border: round $border;
    background: $panel;
    align: center middle;
    text-align: center;
}

#fetch-title {
    color: $accent;
    text-style: bold;
    text-align: center;
    width: 100%;
    margin-bottom: 1;
}

#fetch-url {
    color: $muted;
    text-align: center;
    width: 100%;
    margin-bottom: 1;
}

#fetch-bar {
    width: 100%;
    margin: 1;
}
/* Force the inner bar to respect width */
#fetch-bar .bar--bar {
    width: 100%;
}

ProgressBar {
    width: 100%;
}
"""

LOGO = """\
 ██╗   ██╗████████╗      ██████╗  ██████╗ ██╗    ██╗███╗   ██╗
 ╚██╗ ██╔╝╚══██╔══╝      ██╔══██╗██╔═══██╗██║    ██║████╗  ██║
  ╚████╔╝    ██║   █████╗██║  ██║██║   ██║██║ █╗ ██║██╔██╗ ██║
   ╚██╔╝     ██║   ╚════╝██║  ██║██║   ██║██║███╗██║██║╚██╗██║
    ██║       ██║         ██████╔╝╚██████╔╝╚███╔███╔╝██║ ╚████║
    ╚═╝       ╚═╝         ╚═════╝  ╚═════╝  ╚══╝╚══╝ ╚═╝  ╚═══╝"""


# ─────────────────────────────────────────────
#  Dependency Installer Screen
# ─────────────────────────────────────────────
class DepInstallScreen(Screen):
    class InstallDone(Message):
        pass

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Container(id="dep-screen"):
            with Container(id="dep-box"):
                yield Static("⚠   FIRST-TIME SETUP REQUIRED   ⚠", id="dep-title")
                yield Static(
                    "Some runtime binaries are missing.\nPress Install to download them automatically.",
                    id="dep-subtitle",
                )
                for name in REQUIRED_BINARIES:
                    safe = name.replace(".", "_")
                    with Horizontal(classes="dep-row"):
                        yield Static(
                            f"  {name}", classes="dep-name", id=f"dep-name-{safe}"
                        )
                        yield Static(
                            "  [ waiting ]",
                            classes="dep-status",
                            id=f"dep-status-{safe}",
                        )
                        yield ProgressBar(
                            total=100,
                            show_eta=False,
                            classes="dep-bar",
                            id=f"dep-bar-{safe}",
                        )
                yield RichLog(id="dep-log", markup=True, highlight=True)
                with Horizontal():
                    yield Button(
                        "▶  Install Dependencies",
                        id="dep-install-btn",
                        variant="warning",
                    )
                    yield Button(
                        "✔  Continue to App", id="dep-continue-btn", variant="success"
                    )
        yield Footer()

    def on_mount(self) -> None:
        log = self.query_one("#dep-log", RichLog)
        log.write(f"[dim]Checking binaries in: {BIN_DIR}[/dim]")
        status = check_binaries()
        all_ok = True
        for name, found in status.items():
            safe = name.replace(".", "_")
            st = self.query_one(f"#dep-status-{safe}", Static)
            bar = self.query_one(f"#dep-bar-{safe}", ProgressBar)
            if found:
                st.update("  [green][ OK ][/green]")
                bar.advance(100)
            else:
                st.update("  [red][ MISSING ][/red]")
                all_ok = False
        if all_ok:
            self.query_one("#dep-install-btn", Button).display = False
            self.query_one("#dep-continue-btn", Button).display = True
            log.write("[green]All binaries present — ready![/green]")

    @on(Button.Pressed, "#dep-install-btn")
    def start_install(self) -> None:
        self.query_one("#dep-install-btn", Button).disabled = True
        self._run_install()

    @work(thread=True)
    def _run_install(self) -> None:
        log = self.query_one("#dep-log", RichLog)
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        tmp = BIN_DIR / ".tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        self.app.call_from_thread(log.write, "[yellow]Starting download...[/yellow]")
        try:
            for dep_name, dep in DEPS.items():
                binaries = cast(list[str], dep["binaries"])
                missing = [b for b in binaries if not (BIN_DIR / b).is_file()]
                if not missing:
                    self.app.call_from_thread(
                        log.write, f"[green]✔ {dep_name} already present[/green]"
                    )
                    for b in binaries:
                        self._mark_ok(b)
                    continue

                self.app.call_from_thread(
                    log.write, f"[yellow]↓ Downloading {dep_name} (~130 MB)...[/yellow]"
                )
                zip_path = tmp / str(dep["zip_name"])

                def make_cb(bins=binaries):
                    def cb(downloaded, total):
                        pct = int((downloaded / total) * 100)
                        for b in bins:
                            safe = b.replace(".", "_")
                            try:
                                bar = self.query_one(f"#dep-bar-{safe}", ProgressBar)
                                st = self.query_one(f"#dep-status-{safe}", Static)
                                self.app.call_from_thread(bar.update, progress=pct)
                                self.app.call_from_thread(
                                    st.update, f"  [yellow]{pct:3d}%[/yellow]"
                                )
                            except NoMatches:
                                pass

                    return cb

                _download_with_callback(str(dep["url"]), zip_path, make_cb())
                self.app.call_from_thread(log.write, "[dim]  → Extracting...[/dim]")
                _extract_subfolder(zip_path, str(dep["bin_subpath"]), missing, BIN_DIR)
                for b in missing:
                    self._mark_ok(b)
                    self.app.call_from_thread(log.write, f"[green]  ✔ {b}[/green]")
                zip_path.unlink(missing_ok=True)

        except Exception as exc:
            self.app.call_from_thread(log.write, f"[red]ERROR: {exc}[/red]")
            return
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

        self.app.call_from_thread(
            log.write, "[bold green]All dependencies installed![/bold green]"
        )
        self.app.call_from_thread(self._show_continue_btn)

    def _mark_ok(self, binary: str) -> None:
        safe = binary.replace(".", "_")
        try:
            self.app.call_from_thread(
                self.query_one(f"#dep-status-{safe}", Static).update,
                "  [green][ OK ][/green]",
            )
            self.app.call_from_thread(
                self.query_one(f"#dep-bar-{safe}", ProgressBar).update, progress=100
            )
        except NoMatches:
            pass

    def _show_continue_btn(self) -> None:
        self.query_one("#dep-continue-btn", Button).display = True

    @on(Button.Pressed, "#dep-continue-btn")
    def go_to_app(self) -> None:
        self.post_message(self.InstallDone())


# ─────────────────────────────────────────────
#  Home Screen
# ─────────────────────────────────────────────
class HomeScreen(Screen):
    BINDINGS = [
        Binding("ctrl+h", "show_history", "History"),
        Binding("ctrl+q", "quit_app", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Container(id="splash"):
            with Container(id="logo-box"):
                yield Static(LOGO, id="logo")
                yield Static(
                    "YouTube Downloader  ·  v2.0  ·  Videos & Shorts & Playlists",
                    id="tagline",
                )
            with Container(id="url-input-box"):
                yield Static("▸  Paste a YouTube URL to get started:", id="url-label")
                yield Input(
                    placeholder="https://youtube.com/watch?v=...",
                    id="url-input",
                )
                yield Button("  FETCH INFO & FORMATS  →", id="url-btn")
            with Horizontal(id="shortcuts-box"):
                yield Static("Ctrl+H  History", classes="shortcut-hint")
                yield Static("Ctrl+Q  Quit", classes="shortcut-hint")
                yield Static("Enter  Submit", classes="shortcut-hint")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#url-input", Input).focus()

    @on(Button.Pressed, "#url-btn")
    def fetch_formats(self) -> None:
        url = self.query_one("#url-input", Input).value.strip()
        if not url:
            self.notify("Please enter a YouTube URL", severity="warning")
            return
        if "youtube.com" not in url and "youtu.be" not in url:
            self.notify("Doesn't look like a YouTube URL", severity="warning")
            return
        self.app.push_screen(FetchingScreen(url))

    @on(Input.Submitted, "#url-input")
    def url_submitted(self) -> None:
        self.fetch_formats()

    def action_show_history(self) -> None:
        self.app.push_screen(HistoryScreen())

    def action_quit_app(self) -> None:
        self.app.exit()


# ─────────────────────────────────────────────
#  Fetching Screen
# ─────────────────────────────────────────────
class FetchingScreen(Screen):
    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Container(id="splash"):
            with Container(id="fetch-box"):
                yield Static("⟳  Fetching video info...", id="fetch-title")
                short_url = self.url[:55] + ("..." if len(self.url) > 55 else "")
                yield Static(short_url, id="fetch-url")
                yield ProgressBar(
                    id="fetch-bar",
                    total=None,

                    show_percentage=False,
                    show_eta=False,
                )
        yield Footer()

    def on_mount(self) -> None:
        self._fetch()

    @work(thread=True)
    def _fetch(self) -> None:
        import yt_dlp

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "ffmpeg_location": str(BIN_DIR),
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
        except Exception as exc:
            self.app.call_from_thread(
                self.notify, f"Failed to fetch: {exc}", severity="error"
            )
            self.app.call_from_thread(self.app.pop_screen)
            return

        self.app.call_from_thread(self._go_format_picker, info)

    def _go_format_picker(self, info: dict) -> None:
        self.app.switch_screen(FormatPickerScreen(self.url, info))


# ─────────────────────────────────────────────
#  Format Picker Screen
# ─────────────────────────────────────────────
class FormatPickerScreen(Screen):
    BINDINGS = [
        Binding("escape", "go_back", "Back"),
    ]

    def __init__(self, url: str, info: dict) -> None:
        super().__init__()
        self.url = url
        self.info = info
        self._mode = "video"
        self._quality = "auto"
        self._audio_fmt = "mp3"
        self._selected_format_id: str | None = None
        self._formats: list[dict] = info.get("formats", [])
        self._row_format_ids: dict[object, str] = {}

    # ── data helpers ──────────────────────
    def _video_formats(self) -> list[dict]:
        all_video: list[dict] = []
        mp4_h264: list[dict] = []

        for f in self._formats:
            if f.get("vcodec", "none") == "none":
                continue
            h = f.get("height")
            if not h:
                continue

            all_video.append(f)

            ext = str(f.get("ext") or "").lower()
            vcodec = str(f.get("vcodec") or "").lower()
            if ext == "mp4" and vcodec.startswith("avc1"):
                mp4_h264.append(f)

        pool = mp4_h264 or all_video
        seen: dict[str, dict] = {}
        for f in pool:
            key = str(f.get("height"))
            if key not in seen or (f.get("tbr") or 0) > (seen[key].get("tbr") or 0):
                seen[key] = f

        return sorted(seen.values(), key=lambda x: x.get("height", 0), reverse=True)

    def _audio_formats(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for f in self._formats:
            if f.get("vcodec", "none") != "none":
                continue
            if f.get("acodec", "none") == "none":
                continue
            acodec = f.get("acodec", "unknown")
            abr = f.get("abr") or 0
            if acodec not in seen or abr > (seen[acodec].get("abr") or 0):
                seen[acodec] = f
        return sorted(seen.values(), key=lambda x: x.get("abr", 0), reverse=True)

    # ── compose ───────────────────────────
    def compose(self) -> ComposeResult:
        info = self.info
        title = info.get("title", "Unknown")
        duration = info.get("duration")
        uploader = info.get("uploader", "")
        dur_str = f"{int(duration) // 60}:{int(duration) % 60:02d}" if duration else "?"

        yield Header(show_clock=True)
        with ScrollableContainer(id="format-screen"):
            with Horizontal(id="format-header"):
                yield Static("  ◈  SELECT FORMAT & QUALITY", id="format-title")
                yield Button("← Back", id="back-btn")
            with Container(id="video-info-box"):
                yield Static(f"  ▸  {title[:80]}", id="video-title-label")
                yield Static(f"     ⏱ {dur_str}   👤 {uploader}", id="video-meta-label")

            with Horizontal(id="type-buttons"):
                yield Button(
                    "🎬  Video + Audio",
                    id="btn-mode-video",
                    classes="type-btn type-btn-active",
                )
                yield Button(
                    "🎵  Audio Only",
                    id="btn-mode-audio",
                    classes="type-btn type-btn-inactive",
                )

            yield DataTable(id="formats-table", cursor_type="row")

            with Horizontal(id="format-actions"):
                yield Button(
                    "⬇  DOWNLOAD MP4",
                    id="download-btn",
                    variant="success",
                )
        yield Footer()

    def on_mount(self) -> None:
        self._populate_table()

    # ── table ─────────────────────────────
    def _populate_table(self) -> None:
        table = self.query_one("#formats-table", DataTable)
        table.clear(columns=True)
        self._row_format_ids = {}
        if self._mode == "video":
            table.add_columns("Resolution", "FPS", "Size")
            for f in self._video_formats():
                h = f.get("height", "?")
                fps = f.get("fps", "?")
                size = f.get("filesize") or f.get("filesize_approx")
                sz_str = f"{size / 1_048_576:.1f} MB" if size else "~?"
                fid = f.get("format_id", "?")
                row_key = table.add_row(f"{h}p", str(fps), sz_str)
                self._row_format_ids[row_key] = str(fid)
        else:
            table.add_columns("Codec", "Bitrate", "Sample Rate", "Size")
            for f in self._audio_formats():
                acodec = (f.get("acodec") or "?")[:14]
                abr = f"{f.get('abr', '?')} kbps"
                asr = f"{f.get('asr', '?')} Hz"
                size = f.get("filesize") or f.get("filesize_approx")
                sz_str = f"{size / 1_048_576:.1f} MB" if size else "~?"
                fid = f.get("format_id", "?")
                row_key = table.add_row(acodec, abr, asr, sz_str)
                self._row_format_ids[row_key] = str(fid)

    # ── events ────────────────────────────
    @on(Button.Pressed, "#btn-mode-video")
    def switch_video(self) -> None:
        self._mode = "video"
        self._quality = "auto"
        self._selected_format_id = None
        self.query_one("#btn-mode-video", Button).set_classes(
            "type-btn type-btn-active"
        )
        self.query_one("#btn-mode-audio", Button).set_classes(
            "type-btn type-btn-inactive"
        )
        self._populate_table()

    @on(Button.Pressed, "#btn-mode-audio")
    def switch_audio(self) -> None:
        self._mode = "audio"
        self._audio_fmt = "mp3"
        self._selected_format_id = None
        self.query_one("#btn-mode-video", Button).set_classes(
            "type-btn type-btn-inactive"
        )
        self.query_one("#btn-mode-audio", Button).set_classes(
            "type-btn type-btn-active"
        )
        self._populate_table()

    @on(DataTable.RowSelected)
    def row_selected(self, event: DataTable.RowSelected) -> None:
        try:
            fid = self._row_format_ids.get(event.row_key)
            if fid:
                self._selected_format_id = fid

            if self._mode == "video":
                table = self.query_one("#formats-table", DataTable)
                row = table.get_row(event.row_key)
                self._quality = str(row[0]).replace("p", "")
        except Exception:
            pass

    def action_go_back(self) -> None:
        self.app.pop_screen()

    @on(Button.Pressed, "#back-btn")
    def back_btn(self) -> None:
        self.app.pop_screen()

    @on(Button.Pressed, "#download-btn")
    def start_download(self) -> None:
        self.app.push_screen(
            DownloadScreen(
                url=self.url,
                info=self.info,
                mode=self._mode,
                quality=self._quality,
                audio_fmt=self._audio_fmt,
                format_id=self._selected_format_id,
            )
        )


# ─────────────────────────────────────────────
#  Download Screen
# ─────────────────────────────────────────────
class DownloadScreen(Screen):
    def __init__(
        self,
        url: str,
        info: dict,
        mode: str,
        quality: str,
        audio_fmt: str,
        format_id: str | None,
    ) -> None:
        super().__init__()
        self.url = url
        self.info = info
        self.mode = mode
        self.quality = quality
        self.audio_fmt = audio_fmt
        self.format_id = format_id
        self._cancelled = False

    def compose(self) -> ComposeResult:
        title = self.info.get("title", "Unknown")[:72]
        yield Header(show_clock=True)
        with Container(id="progress-screen"):
            with Container(id="progress-box"):
                yield Static("⬇  DOWNLOADING", id="dl-title")
                yield Static(f"  {title}", id="dl-video-title")
                yield ProgressBar(id="dl-progress", total=100, show_eta=True)
                yield Static("  Initializing...", id="dl-stats")
                yield RichLog(id="dl-log", markup=True, highlight=True)
                with Horizontal():
                    yield Button("✖  Cancel", id="dl-cancel-btn", variant="error")
                    yield Button(
                        "✔  Done — Back to Home", id="dl-done-btn", variant="success"
                    )
        yield Footer()

    def on_mount(self) -> None:
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        self._start_download()

    def _build_ydl_opts(self) -> dict:
        outtmpl = (
            str(DOWNLOADS_DIR / "%(title)s.mp4")
            if self.mode == "video"
            else str(DOWNLOADS_DIR / "%(title)s.%(ext)s")
        )
        ffmpeg_loc = str(BIN_DIR)
        postprocessors: list[dict] = []

        if self.mode == "audio":
            fmt = "bestaudio/best"
            postprocessors.append(
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": self.audio_fmt,
                    "preferredquality": "320" if self.audio_fmt == "mp3" else "0",
                }
            )
        else:
            if self.format_id:
                fmt = (
                    f"{self.format_id}+bestaudio[ext=m4a]/"
                    f"{self.format_id}+bestaudio/best"
                )
            else:
                fmt = (
                    "bestvideo[vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/"
                    "bestvideo[vcodec^=avc1]+bestaudio/best"
                )
            postprocessors.append(
                {
                    "key": "FFmpegVideoConvertor",
                    "preferedformat": "mp4",
                }
            )

        postprocessors.append({"key": "FFmpegMetadata"})

        def progress_hook(d):
            if self._cancelled:
                raise Exception("Cancelled by user")

            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                downloaded = d.get("downloaded_bytes", 0)
                speed = d.get("speed")
                eta = d.get("eta")
                speed_str = f"{speed / 1024:.0f} KB/s" if speed else "?"
                eta_str = f" · ETA {eta}s" if eta else ""
                if total:
                    pct = int((downloaded / total) * 100)
                    self.app.call_from_thread(
                        self.query_one("#dl-progress", ProgressBar).update,
                        progress=pct,
                    )
                    self.app.call_from_thread(
                        self.query_one("#dl-stats", Static).update,
                        f"  {downloaded / 1_048_576:.1f} / {total / 1_048_576:.1f} MB  ·  {speed_str}{eta_str}",
                    )
                else:
                    self.app.call_from_thread(
                        self.query_one("#dl-stats", Static).update,
                        f"  {downloaded / 1_048_576:.1f} MB downloaded  ·  {speed_str}",
                    )
            elif status == "finished":
                self.app.call_from_thread(
                    self.query_one("#dl-progress", ProgressBar).update,
                    progress=90,
                )
                self.app.call_from_thread(
                    self.query_one("#dl-stats", Static).update,
                    "  Post-processing with ffmpeg...",
                )
                log = self.query_one("#dl-log", RichLog)
                self.app.call_from_thread(
                    log.write, "[dim]  ✔ Download complete, running ffmpeg...[/dim]"
                )

        return {
            "format": fmt,
            "outtmpl": outtmpl,
            "ffmpeg_location": ffmpeg_loc,
            "progress_hooks": [progress_hook],
            "postprocessors": postprocessors,
            "quiet": True,
            "no_warnings": True,
            "merge_output_format": "mp4" if self.mode == "video" else None,
        }

    @work(thread=True)
    def _start_download(self) -> None:
        import yt_dlp

        log = self.query_one("#dl-log", RichLog)
        self.app.call_from_thread(log.write, "[yellow]  ▸ Starting download...[/yellow]")
        if self.mode == "video":
            self.app.call_from_thread(
                log.write,
                f"[dim]  Mode: video  |  Target: MP4  |  Resolution: {self.quality}p[/dim]",
            )
        else:
            self.app.call_from_thread(
                log.write,
                f"[dim]  Mode: audio  |  Format: {self.audio_fmt}[/dim]",
            )
        self.app.call_from_thread(log.write, f"[dim]  Saving to: {DOWNLOADS_DIR}[/dim]")

        try:
            opts = self._build_ydl_opts()
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([self.url])
            self.app.call_from_thread(self._on_success)
        except Exception as exc:
            if self._cancelled:
                self.app.call_from_thread(log.write, "[red]  ✖ Download cancelled.[/red]")
            else:
                self.app.call_from_thread(log.write, f"[red]  ✖ Error: {exc}[/red]")
            self.app.call_from_thread(self._on_error)

    def _on_success(self) -> None:
        log = self.query_one("#dl-log", RichLog)
        log.write(f"[bold green]  ✔ Saved to {DOWNLOADS_DIR}[/bold green]")
        self.query_one("#dl-progress", ProgressBar).update(progress=100)
        self.query_one("#dl-stats", Static).update(
            f"  [bold green]✔ Complete![/bold green]  Saved to {DOWNLOADS_DIR}"
        )
        self.query_one("#dl-cancel-btn", Button).display = False
        self.query_one("#dl-done-btn", Button).display = True
        self.notify("Download complete! 🎉", severity="information")
        _history_append(self.info.get("title", "?"), self.url, self.mode, self.quality)

    def _on_error(self) -> None:
        self.query_one("#dl-cancel-btn", Button).display = False
        btn = self.query_one("#dl-done-btn", Button)
        btn.label = "← Back to Home"
        btn.display = True

    @on(Button.Pressed, "#dl-cancel-btn")
    def cancel_download(self) -> None:
        self._cancelled = True
        self.notify("Cancelling download...", severity="warning")

    @on(Button.Pressed, "#dl-done-btn")
    def go_home(self) -> None:
        self.app.switch_screen(HomeScreen())


# ─────────────────────────────────────────────
#  History Screen
# ─────────────────────────────────────────────
class HistoryScreen(Screen):
    BINDINGS = [Binding("escape", "go_back", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Container(id="history-screen"):
            yield Static("  ◈  DOWNLOAD HISTORY (last 50)", id="history-title")
            yield DataTable(id="history-table", cursor_type="row")
            yield Button("← Back", id="history-back-btn")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#history-table", DataTable)
        table.add_columns("Date", "Title", "Mode", "Quality", "URL")
        rows = _history_read()
        if not rows:
            table.add_row("—", "No history yet", "—", "—", "—")
        else:
            for row in reversed(rows):
                if len(row) >= 5:
                    table.add_row(row[0], row[1], row[3], row[4], row[2][:40])

    def action_go_back(self) -> None:
        self.app.pop_screen()

    @on(Button.Pressed, "#history-back-btn")
    def back(self) -> None:
        self.app.pop_screen()


# ─────────────────────────────────────────────
#  Main App
# ─────────────────────────────────────────────
class YtDownApp(App):
    CSS = APP_CSS
    TITLE = "yt-down"
    SUB_TITLE = "YouTube Downloader"
    BINDINGS = [Binding("ctrl+q", "quit", "Quit")]

    def on_mount(self) -> None:
        if not all_binaries_present():
            self.push_screen(DepInstallScreen())
        else:
            self.push_screen(HomeScreen())

    def on_dep_install_screen_install_done(self, _message) -> None:
        self.switch_screen(HomeScreen())


def main():
    app = YtDownApp()
    app.run()


if __name__ == "__main__":
    main()
