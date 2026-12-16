# AuraPlayer Desktop — Technical Architecture & Handoff Documentation

## 1. Project Overview & Goals

AuraPlayer Desktop (v2.1+) is a standalone Windows desktop music player (`.exe`) paired with a zero-install GitHub Pages Web Companion. It combines an account-synced playlist workflow, bit-perfect WASAPI Exclusive Mode output via `libmpv`, and a minimalist Gemini-inspired dark blue-purple Material 3 UI.

### Primary Requirements & Target Environment
- **Core Playback Goal**: Sign in to YouTube Music and Spotify accounts locally, sync/import playlists and Liked Songs, and stream audio at the highest available bitrate (or automatically prefer matching local lossless FLAC/WAV files on disk).
- **Audiophile Output Goal**: Bypass the Windows audio mixer and resampler via WASAPI Exclusive Mode (`libmpv` with `ao=wasapi` and `audio-exclusive=yes`) to send native sample rates and bit depths straight to an external USB DAC (tested on MOONDROP Dawn Pro on Windows 11).
- **Work Laptop Companion Goal**: Allow listening and session mirroring on a restricted corporate laptop over standard HTTPS/WSS via a free GitHub Pages frontend connected to the host PC over LAN or a Cloudflare Quick Tunnel (`cloudflared`), protected by a 6-digit Session PIN.
- **UI Aesthetic Goal**: Minimalist Gemini-inspired dark midnight blue-to-purple radial gradient canvas (`#1E2559` to `#080911`), rounded pill buttons and inputs, translucent glass-like cards, and a matching Windows 11 dark title bar.
- **Repository & Deployment**: Public GitHub repository `leonard888/music-player` (branch `main`) and live Web Companion at `https://leonard888.github.io/music-player/`.

---

## 2. Technology Stack & Packaging

| Layer | Technology / Library | Role |
|---|---|---|
| Desktop UI | `PySide6>=6.7.0`, `PySide6-Addons>=6.7.0`, `Pillow>=10.4.0` | Qt6 desktop interface (`Fusion` style), embedded `QtWebEngineView` login dialogs, rounded album artwork rendering |
| Audio Engine | `python-mpv>=1.0.7` + bundled `libmpv-2.dll` | Native Windows WASAPI Exclusive/Shared playback, gapless audio, DAC enumeration, live signal-path telemetry |
| Streaming & Metadata | `yt-dlp[default]>=2026.1.0` (`yt-dlp-ejs`), bundled `qjs.exe` (QuickJS-NG), `ytmusicapi>=1.10.0`, `mutagen>=1.47.0` | YouTube Music library/playlist sync, 2026 YouTube JS challenge solving, highest-bitrate stream extraction, local FLAC/WAV/ALAC/DSF tag scanning |
| Online Sync & Jam | `fastapi>=0.115.0`, `uvicorn[standard]>=0.32.0`, `httpx>=0.27.0`, `requests>=2.32.0`, `cloudflared` (optional) | Embedded HTTP/WebSocket mirror server, byte-range local/remote audio streaming proxy, Cloudflare Quick Tunnel wrapper |
| Web Companion | Vanilla HTML5 / CSS3 / JS (`docs/`) | Zero-dependency static web client hosted on GitHub Pages with WebSocket sync and timestamp-matched `<audio>` Jam playback |
| Build & CI/CD | `pyinstaller>=6.10.0`, GitHub Actions (`windows-latest` & `ubuntu-latest`) | Compiles single-file `dist/AuraPlayer.exe` (bundling `libmpv-2.dll`, `qjs.exe`, `docs/`, `ytmusicapi`, `yt_dlp_ejs`) and deploys `docs/` to GitHub Pages |

---

## 3. Repository Structure & Module Map

```text
AuraPlayer/
├── .github/workflows/
│   ├── build-windows-exe.yml        # Downloads libmpv-2.dll + qjs.exe, builds AuraPlayer.exe artifact
│   └── deploy-web-companion.yml     # Publishes docs/ to GitHub Pages
├── docs/
│   ├── index.html                   # Zero-install Web Companion UI
│   ├── styles.css                   # Matching Gemini dark blue-purple radial gradient CSS
│   └── app.js                       # WebSocket state mirror, remote control, 0.65s drift-corrected Jam audio
├── src/
│   ├── __init__.py                  # __version__
│   ├── main.py                      # Entry point; initializes QApplication with app.setStyle("Fusion")
│   ├── config.py                    # AppSettings dataclass & ConfigManager (%APPDATA%\AuraPlayer)
│   ├── models.py                    # Track, Playlist, AudioSignalPath, PlaybackSnapshot dataclasses
│   ├── queue_manager.py             # PlaybackQueueManager: playlist queue, shuffle, repeat, Play Next priority queue
│   ├── audio/
│   │   └── mpv_engine.py            # WasapiAudioEngine, LC_NUMERIC CRT fix, WASAPI Exclusive/Shared logic
│   ├── services/
│   │   ├── ytm_service.py           # YouTubeMusicService: cookie/header auth, playlists, yt-dlp + local cache fallback
│   │   ├── spotify_service.py       # SpotifyService: Web Player bearer token playlist & Liked Songs import
│   │   └── local_library.py         # LocalLibraryService: recursive scanner & title/artist lossless matcher
│   ├── sync/
│   │   ├── server.py                # SyncCompanionServer: FastAPI REST + WebSocket + audio range proxy
│   │   └── tunnel.py                # QuickTunnelManager: spawns cloudflared & captures trycloudflare.com URL
│   └── ui/
│       ├── main_window.py           # MainWindow: nav rail, player bar, threaded resolution, signal path, queue
│       ├── icons.py                 # Crisp vector QPainter icons (transport, shuffle, repeat, volume, nav)
│       ├── auth_dialogs.py          # YouTubeMusicLoginDialog, PasteHeadersDialog, SpotifyLoginDialog
│       └── theme.py                 # Gemini QSS generator & Windows 11 DWM dark title bar helper
├── auraplayer.spec                  # PyInstaller single-file EXE spec
├── build_exe.bat                    # Local Windows 1-click EXE build script
├── run.bat                          # Local Python dev launcher
├── requirements.txt
├── LICENSE                          # GPL-3.0
└── README.md
```

### Persistent Local Storage Paths (Host Windows PC)
All user state and credentials live outside the repository under `%APPDATA%\AuraPlayer\` (never commit these files to Git):
- `settings.json` — Audio device, WASAPI Exclusive flag, volume, volume lock, gapless setting, theme mode (`ui_theme_v2`), local music folders, sync port (`8765`), 6-digit `sync_pin`, and GitHub Pages URL.
- `cookies/ytm_browser.json` — Authenticated `ytmusicapi` browser headers (`cookie`, `authorization`, `x-origin`, `x-goog-authuser`).
- `cookies/ytm_cookies.txt` — Netscape-format cookies passed to `yt-dlp` when signed in via QtWebEngine.
- `cookies/spotify_session.json` — Captured Spotify Web Player bearer token and expiration timestamp.
- `cache/<video_id>.<ext>` — Locally buffered audio files downloaded by `yt-dlp` when direct remote streaming is blocked.

---

## 4. Core Runtime Pipelines

### A. Track Resolution & Audio Playback Flow
1. User double-clicks a track in Discover & Search, My Playlists, or Local Lossless Library (`MainWindow._play_current_track()` spawns a background thread).
2. **Resolution Priority**:
   - If `track.source == "local"`: plays `track.source_uri` directly via `WasapiAudioEngine.play()`.
   - Otherwise checks `LocalLibraryService.match_local_lossless(title, artist)` first; if a matching local lossless file exists, plays the local file.
   - If `track.source == "spotify"`: resolves the track via `YouTubeMusicService.find_best_match(title, artist)` to obtain a YouTube `videoId`.
   - Calls `YouTubeMusicService.resolve_highest_bitrate_stream(video_id)`, which returns an existing cached file in `cache/` if present, or extracts `bestaudio[acodec^=mp4a][abr>=200]/bestaudio[acodec=opus]/bestaudio/best` via `yt-dlp` using IPv4 (`source_address: 0.0.0.0`) and bundled QuickJS-NG (`qjs.exe`).
3. **Stream Failure Auto-Fallback**: If `libmpv` fires an `end-file` event with `reason == 4` (e.g., HTTP 403 from `googlevideo`), `MainWindow._handle_playback_error()` invokes `YouTubeMusicService.download_audio_to_cache(video_id)` once per track and replays the downloaded file locally through WASAPI.
4. **Telemetry Loop**: A 500 ms `QTimer` (`_tick_ui`) updates position/duration sliders, queries `WasapiAudioEngine.get_signal_path()`, and updates both the bottom signal-path badge and the Audio Engine Log in settings.

### B. Online Jam & Work Laptop Companion Flow
- `SyncCompanionServer` runs `uvicorn` on `0.0.0.0:8765` in a daemon thread and mounts `docs/` at `/` for direct LAN/tunnel access.
- Endpoints (protected by `?pin=<6-digit-pin>` except `/api/health`):
  - `GET /api/health`
  - `GET /api/state?pin=...`
  - `GET /api/playlists?pin=...`
  - `POST /api/control?pin=...`
  - `GET /api/stream/{track_id}?pin=...`
  - `WS /ws?pin=...`

---

## 5. Completed Work & Critical Guardrails (Avoid Regressions)

- **Never remove `_force_c_numeric_locale()`** in `src/audio/mpv_engine.py` — doing so immediately re-introduces the Qt6 + `libmpv` Windows startup access violation (`0x0000000000000048`).
- **Never remove `collect_data_files("ytmusicapi")`, `yt_dlp_ejs`, `libmpv-2.dll`, or `qjs.exe`** from `auraplayer.spec` or `build-windows-exe.yml`.
- **Keep `app.setStyle("Fusion")`** in `src/main.py` so Qt6 honors pill `border-radius` and gradient stylesheets on Windows 11.
- **Keep credentials out of Git**: Never hardcode or commit cookies, `SAPISIDHASH` headers, or `%APPDATA%\AuraPlayer\cookies\*` files into the public repository `leonard888/music-player`.

---

## 6. Build & Run Commands

- **Run locally from source (Windows)**: `.\run.bat` (or `python -m src.main` inside `.venv`).
- **Compile `.exe` locally (Windows)**: `.\build_exe.bat` (auto-fetches `libmpv-2.dll` and `qjs.exe`, outputs `dist\AuraPlayer.exe`).
- **Cloud `.exe` Build & GitHub Pages Deploy**: Push to `main` on `leonard888/music-player`.
