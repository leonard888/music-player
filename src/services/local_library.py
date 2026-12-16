"""Local Lossless & Hi-Res music scanner (FLAC, WAV, ALAC, M4A, MP3, Opus, DSF)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, List, Optional

from mutagen import File as MutagenFile

from src.models import Playlist, Track

SUPPORTED_EXTENSIONS = {".flac", ".wav", ".alac", ".m4a", ".mp3", ".ogg", ".opus", ".aiff", ".dsf"}


class LocalLibraryService:
    def __init__(self, folders: List[str]) -> None:
        self.folders = folders
        self.tracks: List[Track] = []
        self._lookup_index: Dict[str, Track] = {}

    def scan(self, folders: Optional[List[str]] = None) -> List[Track]:
        if folders is not None:
            self.folders = folders
        found: List[Track] = []
        self._lookup_index.clear()

        for folder in self.folders:
            root = Path(folder)
            if not root.exists():
                continue
            for file_path in root.rglob("*"):
                if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue
                track = self._read_track(file_path)
                found.append(track)
                key = self._norm_key(track.artist, track.title)
                self._lookup_index[key] = track

        self.tracks = sorted(found, key=lambda t: (t.artist.lower(), t.album.lower(), t.title.lower()))
        return self.tracks

    def get_playlist(self) -> Playlist:
        return Playlist(
            id="local:all",
            name=f"Local Lossless Library ({len(self.tracks)})",
            source="local",
            description="Bit-perfect local audio files on this PC",
            tracks=self.tracks,
        )

    def match_local_lossless(self, title: str, artist: str) -> Optional[Track]:
        return self._lookup_index.get(self._norm_key(artist, title))

    @staticmethod
    def _norm_key(artist: str, title: str) -> str:
        return f"{artist.strip().lower()}::{title.strip().lower()}"

    @staticmethod
    def _read_track(path: Path) -> Track:
        tid = "local:" + hashlib.md5(str(path).encode("utf-8")).hexdigest()[:12]
        title = path.stem
        artist = "Unknown Artist"
        album = path.parent.name
        duration = 0.0
        sample_rate = 0
        bit_depth = 0
        bitrate = 0
        codec = path.suffix.lstrip(".").upper()

        try:
            audio = MutagenFile(path, easy=True)
            if audio:
                title = (audio.get("title") or [title])[0]
                artist = (audio.get("artist") or [artist])[0]
                album = (audio.get("album") or [album])[0]
            raw = MutagenFile(path)
            if raw and getattr(raw, "info", None):
                info = raw.info
                duration = float(getattr(info, "length", 0.0) or 0.0)
                sample_rate = int(getattr(info, "sample_rate", 0) or 0)
                bit_depth = int(getattr(info, "bits_per_sample", 0) or 0)
                br = getattr(info, "bitrate", 0) or 0
                bitrate = int(br / 1000) if br else 0
        except Exception:
            pass

        return Track(
            id=tid,
            title=title,
            artist=artist,
            album=album,
            duration_sec=duration,
            source="local",
            source_uri=str(path),
            codec=codec,
            bitrate_kbps=bitrate,
            sample_rate_hz=sample_rate,
            bit_depth=bit_depth,
        )
