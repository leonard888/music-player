"""Application configuration, secure local storage paths, and settings manager."""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List


def get_app_data_dir() -> Path:
    """Return per-user AppData directory for settings, cookies, and cache."""
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    path = Path(base) / "AuraPlayer"
    path.mkdir(parents=True, exist_ok=True)
    (path / "cookies").mkdir(exist_ok=True)
    (path / "cache").mkdir(exist_ok=True)
    return path


@dataclass
class AppSettings:
    # Audio / WASAPI Exclusive settings (MusicBee-style)
    wasapi_exclusive: bool = True
    audio_device: str = "auto"
    bit_perfect_volume_lock: bool = False
    gapless_playback: bool = True
    preferred_stream_quality: str = "highest"
    volume: int = 35

    # UI / Gemini Midnight Blue-Purple Theme
    theme_mode: str = "dark"
    ui_theme_v2: bool = True
    dynamic_color_from_art: bool = False
    accent_color: str = "#7B61FF"

    # Local Library
    local_folders: List[str] = field(default_factory=list)

    # Spotify OAuth PKCE (optional custom client ID; also supports web session login)
    spotify_client_id: str = ""

    # Online Jam / Mirror Companion (for restricted work laptops)
    sync_server_port: int = 8765
    sync_pin: str = field(default_factory=lambda: f"{secrets.randbelow(900000) + 100000}")
    github_pages_url: str = ""
    auto_start_tunnel: bool = False


class ConfigManager:
    def __init__(self) -> None:
        self.app_dir = get_app_data_dir()
        self.cache_dir = self.app_dir / "cache"
        self.settings_path = self.app_dir / "settings.json"
        self.ytm_cookies_path = self.app_dir / "cookies" / "ytm_cookies.txt"
        self.ytm_headers_path = self.app_dir / "cookies" / "ytm_browser.json"
        self.spotify_token_path = self.app_dir / "cookies" / "spotify_session.json"
        self.settings = self.load()

    def load(self) -> AppSettings:
        if self.settings_path.exists():
            try:
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                valid_keys = {f.name for f in AppSettings.__dataclass_fields__.values()}
                filtered = {k: v for k, v in data.items() if k in valid_keys}
                if not data.get("ui_theme_v2"):
                    filtered["theme_mode"] = "dark"
                    filtered["accent_color"] = "#7B61FF"
                    filtered["dynamic_color_from_art"] = False
                    filtered["ui_theme_v2"] = True
                    migrated = AppSettings(**filtered)
                    self.save(migrated)
                    return migrated
                return AppSettings(**filtered)
            except Exception:
                pass
        settings = AppSettings()
        self.save(settings)
        return settings

    def save(self, settings: AppSettings | None = None) -> None:
        if settings is not None:
            self.settings = settings
        self.settings_path.write_text(
            json.dumps(asdict(self.settings), indent=2),
            encoding="utf-8",
        )

    def regenerate_pin(self) -> str:
        self.settings.sync_pin = f"{secrets.randbelow(900000) + 100000}"
        self.save()
        return self.settings.sync_pin
