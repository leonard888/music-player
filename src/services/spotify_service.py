"""Spotify account integration for importing playlists and Liked Songs."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List

import requests

from src.models import Playlist, Track


class SpotifyService:
    API_BASE = "https://api.spotify.com/v1"

    def __init__(self, token_path: Path) -> None:
        self.token_path = token_path
        self._access_token: str = ""
        self._expires_at: float = 0.0
        self._load_token()

    def _load_token(self) -> None:
        if not self.token_path.exists():
            return
        try:
            data = json.loads(self.token_path.read_text(encoding="utf-8"))
            self._access_token = data.get("access_token", "")
            self._expires_at = float(data.get("expires_at", 0.0))
        except Exception:
            pass

    @property
    def is_logged_in(self) -> bool:
        return bool(self._access_token) and (self._expires_at == 0 or self._expires_at > time.time())

    def save_access_token(self, access_token: str, expires_in_sec: int = 3600) -> None:
        self._access_token = access_token.strip()
        self._expires_at = time.time() + max(300, expires_in_sec)
        self.token_path.write_text(
            json.dumps(
                {
                    "access_token": self._access_token,
                    "expires_at": self._expires_at,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def logout(self) -> None:
        self._access_token = ""
        self._expires_at = 0.0
        if self.token_path.exists():
            self.token_path.unlink(missing_ok=True)

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token}"}

    def get_user_playlists(self) -> List[Playlist]:
        if not self.is_logged_in:
            return []
        playlists: List[Playlist] = [
            Playlist(
                id="spotify:liked",
                name="Spotify Liked Songs",
                source="spotify",
                description="Your saved Spotify tracks",
            )
        ]
        url = f"{self.API_BASE}/me/playlists?limit=50"
        try:
            while url:
                resp = requests.get(url, headers=self._headers(), timeout=15)
                if resp.status_code != 200:
                    break
                payload = resp.json()
                for item in payload.get("items", []):
                    if not item:
                        continue
                    imgs = item.get("images") or []
                    art = imgs[0].get("url", "") if imgs else ""
                    playlists.append(
                        Playlist(
                            id=f"spotify:{item['id']}",
                            name=item.get("name", "Spotify Playlist"),
                            source="spotify",
                            description=item.get("description", "") or "",
                            artwork_url=art,
                        )
                    )
                url = payload.get("next")
        except Exception:
            pass
        return playlists

    def get_playlist_tracks(self, playlist_id: str) -> List[Track]:
        if not self.is_logged_in:
            return []
        clean_id = playlist_id.replace("spotify:", "")
        url = (
            f"{self.API_BASE}/me/tracks?limit=50"
            if clean_id == "liked"
            else f"{self.API_BASE}/playlists/{clean_id}/tracks?limit=100"
        )
        tracks: List[Track] = []
        try:
            while url and len(tracks) < 500:
                resp = requests.get(url, headers=self._headers(), timeout=15)
                if resp.status_code != 200:
                    break
                payload = resp.json()
                for entry in payload.get("items", []):
                    t = entry.get("track") if isinstance(entry, dict) else None
                    if not t or not t.get("id"):
                        continue
                    artists = ", ".join(a.get("name", "") for a in (t.get("artists") or []))
                    album_obj = t.get("album") or {}
                    imgs = album_obj.get("images") or []
                    art = imgs[0].get("url", "") if imgs else ""
                    tracks.append(
                        Track(
                            id=f"spotify:{t['id']}",
                            title=t.get("name", "Unknown Track"),
                            artist=artists or "Unknown Artist",
                            album=album_obj.get("name", ""),
                            duration_sec=float(t.get("duration_ms", 0)) / 1000.0,
                            source="spotify",
                            source_uri=t["id"],
                            artwork_url=art,
                        )
                    )
                url = payload.get("next")
        except Exception:
            pass
        return tracks
