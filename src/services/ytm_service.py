"""YouTube Music authentication, playlist sync, search, and bulletproof 2026 stream playback.

v2.1 Fixes:
1. Strict `.youtube.com` cookie isolation (prevents `.google.com` duplicate cookie collisions
   that caused ytmusicapi's SAPISIDHASH auth to silently return 0 playlists).
2. Proper `ytmusicapi` browser.json fields (`cookie`, `x-goog-authuser`, `x-origin`, `origin`,
   `authorization`) + optional `ytmusicapi.setup(headers_raw=...)` backup import.
3. Real authentication check + always includes YouTube Music "Liked Songs" (`LM`).
4. 2026 `yt-dlp` EJS support: auto-detects bundled `qjs.exe` (QuickJS-NG), `deno`, or `node`,
   forces IPv4 (`source_address: 0.0.0.0`) to prevent YouTube 403s, and provides an automatic
   local cache download fallback (`download_audio_to_cache`) if direct HTTP streaming fails.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests
import yt_dlp
import ytmusicapi
from ytmusicapi import YTMusic

from src.models import Playlist, Track


def _find_js_runtimes() -> Dict[str, Dict[str, str]]:
    """Locate bundled QuickJS-NG (`qjs.exe`), Deno, or Node for 2026 yt-dlp YouTube JS challenges."""
    runtimes: Dict[str, Dict[str, str]] = {}
    search_dirs: List[Path] = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        search_dirs.append(Path(sys._MEIPASS))
    search_dirs.append(Path(__file__).resolve().parents[2])
    search_dirs.append(Path.cwd())

    # 1. Bundled QuickJS-NG (qjs.exe ~2 MB)
    for d in search_dirs:
        for name in ("qjs.exe", "qjs"):
            p = d / name
            if p.exists():
                runtimes["quickjs"] = {"path": str(p)}
                break
        if "quickjs" in runtimes:
            break

    # 2. System Deno / Node / QuickJS if installed on PC
    for rt_name, exe_names in (
        ("deno", ("deno.exe", "deno")),
        ("node", ("node.exe", "node")),
        ("quickjs", ("qjs.exe", "qjs")),
    ):
        if rt_name in runtimes:
            continue
        for exe in exe_names:
            found = shutil.which(exe)
            if found:
                runtimes[rt_name] = {"path": found}
                break

    return runtimes


class YouTubeMusicService:
    def __init__(self, cookies_path: Path, browser_headers_path: Path, cache_dir: Path) -> None:
        self.cookies_path = cookies_path
        self.browser_headers_path = browser_headers_path
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._ytm: Optional[YTMusic] = None
        self._stream_cache: Dict[str, Tuple[str, float, Dict]] = {}
        self._locks_guard = threading.Lock()
        self._download_locks: Dict[str, threading.Lock] = {}
        self.direct_stream_blocked: bool = False
        self.last_error: str = ""
        self._is_authenticated: bool = False
        self._init_client()

    def _init_client(self) -> None:
        self._is_authenticated = False
        if self.browser_headers_path.exists():
            try:
                data = json.loads(self.browser_headers_path.read_text(encoding="utf-8"))
                cookie_str = data.get("cookie") or data.get("Cookie") or ""
                if "__Secure-3PAPISID=" in cookie_str or "SAPISID=" in cookie_str:
                    self._ytm = YTMusic(str(self.browser_headers_path))
                    self._is_authenticated = True
                    self.last_error = ""
                    return
                else:
                    self.last_error = "YouTube Music session cookie missing SAPISID — please sign in again."
            except Exception as exc:
                self.last_error = f"YTM auth load failed: {exc}"
        self._ytm = YTMusic()

    @property
    def is_logged_in(self) -> bool:
        return self._is_authenticated

    def save_browser_cookies(self, cookies: List[Dict]) -> Tuple[bool, str]:
        """Save strictly deduplicated `.youtube.com` cookies into Netscape cookies.txt + ytmusicapi JSON."""
        # 1. Write Netscape cookies.txt for yt-dlp (allows Premium 256kbps AAC / 160kbps Opus)
        lines = ["# Netscape HTTP Cookie File", "# Generated locally by AuraPlayer"]
        yt_cookie_map: Dict[str, Tuple[int, str]] = {}  # name -> (priority, value)

        for c in cookies:
            domain = str(c.get("domain", "")).lower()
            name = str(c.get("name", "")).strip()
            value = str(c.get("value", "")).strip()
            if not name or not domain:
                continue

            # Write youtube/google cookies to Netscape file for yt-dlp
            if "youtube.com" in domain or "google.com" in domain:
                include_sub = "TRUE" if domain.startswith(".") else "FALSE"
                path = c.get("path", "/")
                secure = "TRUE" if c.get("secure", True) else "FALSE"
                expiry = str(int(c.get("expiry") or (time.time() + 86400 * 180)))
                lines.append("\t".join([domain, include_sub, path, secure, expiry, name, value]))

            # CRITICAL FIX: Only use youtube.com cookies for ytmusicapi's Cookie header!
            # Mixing .google.com cookies causes duplicate SAPISID/__Secure-3PAPISID collisions.
            if "youtube.com" in domain:
                prio = 3 if "music.youtube.com" in domain else 2
                prev = yt_cookie_map.get(name)
                if prev is None or prio >= prev[0]:
                    yt_cookie_map[name] = (prio, value)

        sapisid = (
            yt_cookie_map.get("__Secure-3PAPISID", (0, ""))[1]
            or yt_cookie_map.get("SAPISID", (0, ""))[1]
        )
        if not sapisid:
            self.last_error = (
                "Google login was not completed on music.youtube.com yet "
                "(missing __Secure-3PAPISID cookie). Finish signing in before clicking Complete Sign-In, "
                "or use 'Paste Browser Headers'."
            )
            return False, self.last_error

        self.cookies_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        cookie_header = "; ".join(f"{k}={v}" for k, (_, v) in yt_cookie_map.items())
        ts = int(time.time())
        digest = hashlib.sha1(f"{ts} {sapisid} https://music.youtube.com".encode()).hexdigest()

        headers = {
            "user-agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "accept": "*/*",
            "accept-language": "en-US,en;q=0.9",
            "content-type": "application/json",
            "x-goog-authuser": "0",
            "x-origin": "https://music.youtube.com",
            "origin": "https://music.youtube.com",
            "cookie": cookie_header,
            "authorization": f"SAPISIDHASH {ts}_{digest}",
        }
        self.browser_headers_path.write_text(json.dumps(headers, indent=2), encoding="utf-8")
        self._init_client()
        return self.verify_connection()

    def save_raw_browser_headers(self, headers_raw: str) -> Tuple[bool, str]:
        """Backup auth: parse pasted Chrome/Edge DevTools request headers via ytmusicapi.setup()."""
        try:
            ytmusicapi.setup(filepath=str(self.browser_headers_path), headers_raw=headers_raw.strip())
            self._init_client()
            return self.verify_connection()
        except Exception as exc:
            self.last_error = f"Header import failed: {exc}"
            return False, self.last_error

    def verify_connection(self) -> Tuple[bool, str]:
        """Confirm authenticated library access right away instead of showing a fake Connected badge."""
        if not self._is_authenticated or not self._ytm:
            return False, self.last_error or "Not signed in to YouTube Music."
        try:
            pls = self._ytm.get_library_playlists(limit=5)
            self.last_error = ""
            return True, f"Connected to YouTube Music ({len(pls)} library playlists found)."
        except Exception as exc:
            self._is_authenticated = False
            self.last_error = f"YouTube Music rejected session: {exc}"
            return False, self.last_error

    def logout(self) -> None:
        for p in (self.cookies_path, self.browser_headers_path):
            if p.exists():
                p.unlink(missing_ok=True)
        self._is_authenticated = False
        self._ytm = YTMusic()

    def get_user_playlists(self) -> List[Playlist]:
        """Fetch Liked Songs + the logged-in user's YouTube Music playlists."""
        if not self._is_authenticated or not self._ytm:
            return []
        playlists: List[Playlist] = [
            Playlist(
                id="ytm:LM",
                name="YouTube Music Liked Songs",
                source="ytm",
                description="Your liked tracks on YouTube Music",
            )
        ]
        seen_ids = {"LM"}
        try:
            raw_list = self._ytm.get_library_playlists(limit=50)
            for item in raw_list:
                pid = item.get("playlistId")
                if not pid or pid in seen_ids:
                    continue
                seen_ids.add(pid)
                thumbs = item.get("thumbnails") or []
                art = thumbs[-1].get("url", "") if thumbs else ""
                playlists.append(
                    Playlist(
                        id=f"ytm:{pid}",
                        name=item.get("title", "Untitled Playlist"),
                        source="ytm",
                        description=item.get("description", "") or "",
                        artwork_url=art,
                    )
                )
            self.last_error = ""
        except Exception as exc:
            self.last_error = f"Playlist sync error: {exc}"
        return playlists

    def get_playlist_tracks(self, playlist_id: str) -> List[Track]:
        if not self._ytm:
            return []
        clean_id = playlist_id.replace("ytm:", "")
        tracks: List[Track] = []
        try:
            data = (
                self._ytm.get_liked_songs(limit=200)
                if clean_id == "LM"
                else self._ytm.get_playlist(clean_id, limit=250)
            )
            for item in data.get("tracks", []):
                track = self._parse_ytm_track(item)
                if track:
                    tracks.append(track)
            self.last_error = ""
        except Exception as exc:
            self.last_error = f"Failed to load tracks: {exc}"
        return tracks

    def search_tracks(self, query: str, limit: int = 20) -> List[Track]:
        if not self._ytm:
            return []
        results = []
        try:
            items = self._ytm.search(query, filter="songs", limit=limit)
            for item in items:
                track = self._parse_ytm_track(item)
                if track:
                    results.append(track)
        except Exception as exc:
            self.last_error = f"Search error: {exc}"
        return results

    def get_search_suggestions(self, query: str, limit: int = 8) -> List[str]:
        """Return live autocomplete suggestions while the user types in the search bar."""
        q = (query or "").strip()
        if len(q) < 2:
            return []
        suggestions: List[str] = []
        if self._ytm:
            try:
                raw = self._ytm.get_search_suggestions(q) or []
                for item in raw:
                    text = item if isinstance(item, str) else str(item.get("text", "") if isinstance(item, dict) else "")
                    text = text.strip()
                    if text and text not in suggestions:
                        suggestions.append(text)
                    if len(suggestions) >= limit:
                        return suggestions
            except Exception:
                pass

        # Fast public YouTube Music suggest fallback if ytmusicapi returned empty
        if not suggestions:
            try:
                resp = requests.get(
                    "https://suggestqueries-clients6.youtube.com/complete/search",
                    params={"client": "youtube", "ds": "yt", "q": q},
                    timeout=3,
                )
                if resp.status_code == 200:
                    body = resp.text
                    start = body.find("(")
                    end = body.rfind(")")
                    if start != -1 and end > start:
                        parsed = json.loads(body[start + 1 : end])
                        for entry in parsed[1]:
                            if isinstance(entry, list) and entry:
                                text = str(entry[0]).strip()
                                if text and text not in suggestions:
                                    suggestions.append(text)
                                if len(suggestions) >= limit:
                                    break
            except Exception:
                pass
        return suggestions

    def get_home_recommendations(self, max_per_section: int = 10) -> Dict[str, List[Track]]:
        """Fetch YouTube Music 'Listen again' / Quick Picks and 'Recently played' history."""
        listen_again: List[Track] = []
        recently_played: List[Track] = []
        seen_la: set[str] = set()
        seen_rp: set[str] = set()

        if not self._ytm or not self._is_authenticated:
            return {"listen_again": [], "recently_played": []}

        # 1. Recently played from YTM listening history
        try:
            hist = self._ytm.get_history() or []
            for item in hist:
                track = self._parse_ytm_track(item)
                if track and track.id not in seen_rp:
                    seen_rp.add(track.id)
                    recently_played.append(track)
                    if len(recently_played) >= max_per_section:
                        break
        except Exception:
            pass

        # 2. Listen again / Quick picks / Forgotten favorites from YTM Home feed
        try:
            shelves = self._ytm.get_home(limit=6) or []
            preferred_keywords = ("listen again", "quick picks", "replay", "favorites", "favourites")
            ordered_shelves = sorted(
                shelves,
                key=lambda s: 0 if any(k in str(s.get("title", "")).lower() for k in preferred_keywords) else 1,
            )
            for shelf in ordered_shelves:
                for item in shelf.get("contents") or []:
                    if not isinstance(item, dict) or not item.get("videoId"):
                        continue
                    track = self._parse_ytm_track(item)
                    if track and track.id not in seen_la:
                        seen_la.add(track.id)
                        listen_again.append(track)
                        if len(listen_again) >= max_per_section:
                            break
                if len(listen_again) >= max_per_section:
                    break
        except Exception:
            pass

        return {"listen_again": listen_again, "recently_played": recently_played}

    def get_artist_page(self, artist_name: str, artist_id: str = "") -> Dict:
        """Fetch an artist's profile, top songs, albums, singles, and playlists from YouTube Music."""
        result = {
            "name": artist_name,
            "artist_id": artist_id,
            "description": "",
            "subscribers": "",
            "artwork_url": "",
            "top_songs": [],
            "collections": [],
        }
        if not self._ytm:
            return result

        browse_id = (artist_id or "").strip()
        if not browse_id and artist_name:
            # Take primary artist name if comma-separated
            primary = artist_name.split(",")[0].strip()
            try:
                hits = self._ytm.search(primary, filter="artists", limit=3) or []
                for h in hits:
                    bid = h.get("browseId")
                    if bid:
                        browse_id = bid
                        break
            except Exception:
                pass

        if not browse_id:
            return result

        result["artist_id"] = browse_id
        try:
            data = self._ytm.get_artist(browse_id) or {}
        except Exception as exc:
            self.last_error = f"Artist load error: {exc}"
            return result

        result["name"] = data.get("name") or artist_name
        result["description"] = (data.get("description") or "").strip()
        result["subscribers"] = str(data.get("subscribers") or "").strip()
        thumbs = data.get("thumbnails") or []
        if thumbs:
            result["artwork_url"] = thumbs[-1].get("url", "")

        # Top Songs
        top_songs: List[Track] = []
        songs_sec = data.get("songs") or {}
        songs_browse_id = songs_sec.get("browseId")
        if songs_browse_id:
            try:
                pl_data = self._ytm.get_playlist(songs_browse_id, limit=25) or {}
                for item in pl_data.get("tracks") or []:
                    t = self._parse_ytm_track(item)
                    if t:
                        if not t.artist_id:
                            t.artist_id = browse_id
                        top_songs.append(t)
            except Exception:
                pass
        if not top_songs:
            for item in songs_sec.get("results") or []:
                t = self._parse_ytm_track(item)
                if t:
                    if not t.artist_id:
                        t.artist_id = browse_id
                    top_songs.append(t)
        result["top_songs"] = top_songs

        # Albums, Singles & Featured Playlists
        collections: List[Playlist] = []
        seen_cids: set[str] = set()
        for key, kind_label, src_type in (
            ("albums", "Album", "ytm_album"),
            ("singles", "Single / EP", "ytm_album"),
            ("playlists", "Playlist", "ytm"),
        ):
            sec = data.get(key) or {}
            for item in sec.get("results") or []:
                cid = item.get("browseId") or item.get("playlistId") or ""
                if not cid or cid in seen_cids:
                    continue
                seen_cids.add(cid)
                cthumbs = item.get("thumbnails") or []
                cart = cthumbs[-1].get("url", "") if cthumbs else ""
                year = str(item.get("year") or "").strip()
                desc = f"{kind_label} • {year}" if year else kind_label
                collections.append(
                    Playlist(
                        id=cid,
                        name=item.get("title") or "Untitled",
                        source=src_type,
                        description=desc,
                        artwork_url=cart,
                    )
                )
        result["collections"] = collections
        return result

    def get_collection_tracks(self, collection: Playlist) -> List[Track]:
        """Load tracks for an artist's album, single, or playlist."""
        if not self._ytm or not collection.id:
            return []
        if collection.source == "ytm_album":
            try:
                data = self._ytm.get_album(collection.id) or {}
                album_title = data.get("title") or collection.name
                thumbs = data.get("thumbnails") or []
                album_art = thumbs[-1].get("url", "") if thumbs else collection.artwork_url
                tracks: List[Track] = []
                for item in data.get("tracks") or []:
                    t = self._parse_ytm_track(item)
                    if t:
                        if not t.album:
                            t.album = album_title
                        if not t.artwork_url:
                            t.artwork_url = album_art
                        tracks.append(t)
                return tracks
            except Exception as exc:
                self.last_error = f"Album load error: {exc}"
                return []
        return self.get_playlist_tracks(collection.id)

    def find_best_match(self, title: str, artist: str) -> Optional[Track]:
        query = f"{artist} - {title}"
        hits = self.search_tracks(query, limit=3)
        return hits[0] if hits else None

    def get_radio_recommendations(self, video_id: str, limit: int = 25) -> List[Track]:
        """Fetch YouTube Music Radio / Watch Playlist recommendations for a seed track."""
        if not self._ytm or not video_id:
            return []
        raw_tracks: List[Dict] = []
        for use_radio in (True, False):
            try:
                data = self._ytm.get_watch_playlist(
                    videoId=video_id,
                    limit=limit + 1,
                    radio=use_radio,
                )
                raw_tracks = data.get("tracks") or []
                if len(raw_tracks) > 1:
                    break
            except Exception:
                continue

        recs: List[Track] = []
        seen = {video_id}
        for item in raw_tracks:
            track = self._parse_ytm_track(item)
            if not track or track.source_uri in seen:
                continue
            seen.add(track.source_uri)
            recs.append(track)
            if len(recs) >= limit:
                break
        return recs

    def _base_ydl_opts(self, use_cookies: bool = True) -> Dict:
        opts: Dict = {
            "format": "bestaudio[acodec^=mp4a][abr>=200]/bestaudio[acodec=opus]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "source_address": "0.0.0.0",  # Force IPv4 to avoid YouTube 2026 IPv6 403s
            "remote_components": ["ejs:github"],
        }
        runtimes = _find_js_runtimes()
        if runtimes:
            opts["js_runtimes"] = runtimes
        if use_cookies and self.cookies_path.exists():
            opts["cookiefile"] = str(self.cookies_path)
        return opts

    def _get_video_lock(self, video_id: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._download_locks.get(video_id)
            if lock is None:
                lock = threading.Lock()
                self._download_locks[video_id] = lock
            return lock

    def get_cached_audio_path(self, video_id: str) -> Optional[Path]:
        for p in self.cache_dir.glob(f"{video_id}.*"):
            if p.is_file() and p.stat().st_size > 16384 and p.suffix.lower() not in (".part", ".ytdl"):
                try:
                    os.utime(p, None)
                except OSError:
                    pass
                return p
        return None

    def is_cached(self, video_id: str) -> bool:
        return self.get_cached_audio_path(video_id) is not None

    def _prune_cache(self, max_bytes: int = 1024 * 1024 * 1024) -> None:
        """Keep local audio cache under max_bytes (default 1 GiB) using LRU eviction."""
        try:
            files = [
                p
                for p in self.cache_dir.iterdir()
                if p.is_file() and p.suffix.lower() not in (".part", ".ytdl")
            ]
            total = sum(p.stat().st_size for p in files)
            if total <= max_bytes:
                return
            files.sort(key=lambda p: p.stat().st_mtime)
            for p in files:
                if total <= max_bytes * 0.85:
                    break
                try:
                    sz = p.stat().st_size
                    p.unlink(missing_ok=True)
                    total -= sz
                except OSError:
                    pass
        except Exception:
            pass

    def resolve_highest_bitrate_stream(self, video_id: str) -> Tuple[str, Dict]:
        """Resolve highest-bitrate stream URL (or return already-cached local audio path)."""
        cached_file = self.get_cached_audio_path(video_id)
        if cached_file:
            return str(cached_file), {
                "codec": cached_file.suffix.lstrip(".").upper(),
                "bitrate_kbps": 0,
                "sample_rate_hz": 48000,
                "http_headers": {},
                "duration_sec": 0.0,
                "is_local_cache": True,
            }

        # If direct streaming was already blocked (HTTP 403) in this session, go straight to local cache
        # to avoid the wasted remote-probe -> 403 -> retry delay.
        if self.direct_stream_blocked:
            local_path = self.download_audio_to_cache(video_id)
            return str(local_path), {
                "codec": local_path.suffix.lstrip(".").upper(),
                "bitrate_kbps": 0,
                "sample_rate_hz": 48000,
                "http_headers": {},
                "duration_sec": 0.0,
                "is_local_cache": True,
            }

        cached = self._stream_cache.get(video_id)
        if cached and cached[1] > time.time():
            return cached[0], cached[2]

        url = f"https://www.youtube.com/watch?v={video_id}"
        last_exc: Optional[Exception] = None

        # Try authenticated extraction first (unlocks 256kbps AAC Premium), then anonymous fallback
        attempts = [True, False] if self.cookies_path.exists() else [False]
        for use_cookies in attempts:
            try:
                opts = self._base_ydl_opts(use_cookies=use_cookies)
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    stream_url = info.get("url", "")
                    if not stream_url:
                        continue
                    meta = {
                        "codec": info.get("acodec") or info.get("ext") or "opus",
                        "bitrate_kbps": int(info.get("abr") or info.get("tbr") or 0),
                        "sample_rate_hz": int(info.get("asr") or 48000),
                        "http_headers": info.get("http_headers") or {},
                        "duration_sec": float(info.get("duration") or 0.0),
                        "is_local_cache": False,
                    }
                    self._stream_cache[video_id] = (stream_url, time.time() + 1800, meta)
                    return stream_url, meta
            except Exception as exc:
                last_exc = exc

        raise RuntimeError(f"Could not extract YouTube stream: {last_exc}")

    def download_audio_to_cache(self, video_id: str) -> Path:
        """Thread-safe local audio cache download via yt-dlp (deduplicated per video_id)."""
        lock = self._get_video_lock(video_id)
        with lock:
            existing = self.get_cached_audio_path(video_id)
            if existing:
                return existing

            url = f"https://www.youtube.com/watch?v={video_id}"
            out_tmpl = str(self.cache_dir / f"{video_id}.%(ext)s")
            last_exc: Optional[Exception] = None

            attempts = [True, False] if self.cookies_path.exists() else [False]
            for use_cookies in attempts:
                try:
                    opts = self._base_ydl_opts(use_cookies=use_cookies)
                    opts["outtmpl"] = out_tmpl
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        ydl.download([url])
                    found = self.get_cached_audio_path(video_id)
                    if found:
                        self._prune_cache()
                        return found
                except Exception as exc:
                    last_exc = exc

            raise RuntimeError(f"Audio cache download failed: {last_exc}")

    @staticmethod
    def _parse_duration_str(length_str: str) -> float:
        parts = [p for p in str(length_str or "").strip().split(":") if p.isdigit()]
        if len(parts) == 2:
            return float(int(parts[0]) * 60 + int(parts[1]))
        if len(parts) == 3:
            return float(int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2]))
        return 0.0

    @staticmethod
    def _parse_ytm_track(item: Dict) -> Optional[Track]:
        vid = item.get("videoId")
        if not vid:
            return None
        raw_artists = item.get("artists") or []
        artists = ", ".join(a.get("name", "") for a in raw_artists if a.get("name"))
        artist_id = ""
        for a in raw_artists:
            if isinstance(a, dict) and a.get("id"):
                artist_id = str(a["id"])
                break
        album_obj = item.get("album") or {}
        album = album_obj.get("name", "") if isinstance(album_obj, dict) else str(album_obj)
        thumbs = item.get("thumbnails") or item.get("thumbnail") or []
        art = thumbs[-1].get("url", "") if thumbs else ""
        dur = float(item.get("duration_seconds") or 0.0)
        if dur <= 0.0 and item.get("length"):
            dur = YouTubeMusicService._parse_duration_str(item.get("length", ""))
        return Track(
            id=f"ytm:{vid}",
            title=item.get("title", "Unknown Track"),
            artist=artists or "Unknown Artist",
            artist_id=artist_id,
            album=album,
            duration_sec=dur,
            source="ytm",
            source_uri=vid,
            artwork_url=art,
        )
