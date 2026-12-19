"""Core data models for tracks, playlists, audio signal path, and Jam state."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Track:
    id: str
    title: str
    artist: str
    artist_id: str = ""
    album: str = ""
    duration_sec: float = 0.0
    source: str = "ytm"  # "ytm" | "spotify" | "local"
    source_uri: str = ""
    resolved_stream_url: str = ""
    artwork_url: str = ""
    codec: str = ""
    bitrate_kbps: int = 0
    sample_rate_hz: int = 0
    bit_depth: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def display_artist_album(self) -> str:
        return f"{self.artist} — {self.album}" if self.album else self.artist


@dataclass
class Playlist:
    id: str
    name: str
    source: str  # "ytm" | "spotify" | "local"
    description: str = ""
    artwork_url: str = ""
    tracks: List[Track] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "source": self.source,
            "description": self.description,
            "artwork_url": self.artwork_url,
            "track_count": len(self.tracks),
            "tracks": [t.to_dict() for t in self.tracks],
        }


@dataclass
class AudioSignalPath:
    """Real-time 'Stats for Nerds' / audiophile signal path telemetry."""
    backend: str = "WASAPI"
    exclusive_mode: bool = False
    device_name: str = "Default Audio Device"
    codec: str = "—"
    source_sample_rate_hz: int = 0
    output_sample_rate_hz: int = 0
    bit_depth: str = "—"
    bitrate_kbps: int = 0
    is_bit_perfect: bool = False
    warning: str = ""

    def summary_badge(self) -> str:
        mode = "WASAPI Exclusive" if self.exclusive_mode else "WASAPI Shared"
        sr = f"{self.output_sample_rate_hz / 1000:.1f} kHz" if self.output_sample_rate_hz else ""
        bd = self.bit_depth if self.bit_depth != "—" else ""
        br = f"{self.bitrate_kbps} kbps" if self.bitrate_kbps else ""
        codec_lbl = self.codec.upper() if self.codec and self.codec != "—" else ""
        parts = [p for p in [codec_lbl, bd, sr, br, mode] if p]
        return "  •  ".join(parts) if parts else mode

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PlaybackSnapshot:
    """Serializable session snapshot mirrored to the GitHub Pages Web Companion."""
    is_playing: bool = False
    position_sec: float = 0.0
    duration_sec: float = 0.0
    volume: int = 100
    current_index: int = -1
    current_track: Optional[Track] = None
    queue: List[Track] = field(default_factory=list)
    signal_path: AudioSignalPath = field(default_factory=AudioSignalPath)
    server_timestamp: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_playing": self.is_playing,
            "position_sec": round(self.position_sec, 3),
            "duration_sec": round(self.duration_sec, 3),
            "volume": self.volume,
            "current_index": self.current_index,
            "current_track": self.current_track.to_dict() if self.current_track else None,
            "queue": [t.to_dict() for t in self.queue],
            "signal_path": self.signal_path.to_dict(),
            "server_timestamp": self.server_timestamp,
        }
