"""Application configuration, secure local storage paths, and settings manager."""
from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from src.models import Track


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
        self.history_path = self.app_dir / "history.json"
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


class ListeningHistoryStore:
    """Persists play counts and last-played timestamps in %APPDATA%\\AuraPlayer\\history.json."""

    def __init__(self, history_path: Path, max_entries: int = 300) -> None:
        self.path = history_path
        self.max_entries = max_entries
        self._entries: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._entries = data
        except Exception:
            self._entries = {}

    def _save(self) -> None:
        try:
            if len(self._entries) > self.max_entries:
                ordered = sorted(
                    self._entries.items(),
                    key=lambda kv: float(kv[1].get("last_played", 0.0)),
                    reverse=True,
                )[: self.max_entries]
                self._entries = dict(ordered)
            self.path.write_text(json.dumps(self._entries, indent=2), encoding="utf-8")
        except Exception:
            pass

    def record_play(self, track: Track) -> None:
        if not track or not track.id:
            return
        prev = self._entries.get(track.id) or {}
        self._entries[track.id] = {
            "id": track.id,
            "title": track.title,
            "artist": track.artist,
            "artist_id": track.artist_id,
            "album": track.album,
            "duration_sec": track.duration_sec,
            "source": track.source,
            "source_uri": track.source_uri,
            "artwork_url": track.artwork_url,
            "play_count": int(prev.get("play_count", 0)) + 1,
            "last_played": time.time(),
        }
        self._save()

    @staticmethod
    def _to_track(entry: Dict[str, Any]) -> Track:
        return Track(
            id=str(entry.get("id", "")),
            title=str(entry.get("title", "Unknown Track")),
            artist=str(entry.get("artist", "Unknown Artist")),
            artist_id=str(entry.get("artist_id", "")),
            album=str(entry.get("album", "")),
            duration_sec=float(entry.get("duration_sec", 0.0) or 0.0),
            source=str(entry.get("source", "ytm")),
            source_uri=str(entry.get("source_uri", "")),
            artwork_url=str(entry.get("artwork_url", "")),
        )

    def get_recently_played(self, limit: int = 10) -> List[Track]:
        ordered = sorted(
            self._entries.values(),
            key=lambda e: float(e.get("last_played", 0.0)),
            reverse=True,
        )
        return [self._to_track(e) for e in ordered[:limit]]

    def get_most_played(self, limit: int = 10) -> List[Track]:
        ordered = sorted(
            self._entries.values(),
            key=lambda e: (int(e.get("play_count", 0)), float(e.get("last_played", 0.0))),
            reverse=True,
        )
        return [self._to_track(e) for e in ordered[:limit]]
