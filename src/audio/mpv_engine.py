"""Audiophile audio playback engine powered by libmpv with Windows WASAPI Exclusive Mode.

v2.1 Improvements:
- Proper LC_NUMERIC="C" reset across Python, ucrtbase.dll, and msvcrt.dll for Qt6 compatibility.
- Clean HTTP header handling (sets `user-agent` separately; strips `Accept-Encoding` so FFmpeg/mpv
  does not choke on YouTube/googlevideo streams).
- Live `libmpv` log handler & playback-error callback (`on_playback_error`) so HTTP 403 or
  WASAPI device-busy errors never fail silently.
- Automatic fallback to WASAPI Shared Mode if the DAC is locked by another app (e.g., Chrome).
"""
from __future__ import annotations

import ctypes
import locale
import os
import sys
from collections import deque
from pathlib import Path
from typing import Callable, Deque, Dict, List, Optional

from src.models import AudioSignalPath


def _force_c_numeric_locale() -> None:
    """Reset LC_NUMERIC to 'C' across Python and Windows CRTs after QApplication init."""
    try:
        locale.setlocale(locale.LC_NUMERIC, "C")
    except Exception:
        pass
    if sys.platform.startswith("win"):
        for crt_name in ("ucrtbase.dll", "msvcrt.dll"):
            try:
                crt = ctypes.CDLL(crt_name)
                crt.setlocale.argtypes = [ctypes.c_int, ctypes.c_char_p]
                crt.setlocale.restype = ctypes.c_char_p
                crt.setlocale(4, b"C")
            except Exception:
                pass


def _configure_bundled_mpv_dll() -> None:
    """Ensure PyInstaller-bundled or local libmpv-2.dll is discoverable before importing mpv."""
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS))
    candidates.append(Path(__file__).resolve().parents[2])
    candidates.append(Path.cwd())

    for folder in candidates:
        for dll_name in ("libmpv-2.dll", "mpv-2.dll", "mpv-1.dll"):
            if (folder / dll_name).exists():
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
                if hasattr(os, "add_dll_directory"):
                    try:
                        os.add_dll_directory(str(folder))
                    except OSError:
                        pass
                return


_force_c_numeric_locale()
_configure_bundled_mpv_dll()

try:
    import mpv  # type: ignore
    MPV_AVAILABLE = True
except Exception as exc:
    mpv = None
    MPV_AVAILABLE = False
    MPV_IMPORT_ERROR = str(exc)
else:
    MPV_IMPORT_ERROR = ""


_FORMAT_BIT_DEPTH = {
    "u8": "8-bit PCM",
    "s16": "16-bit PCM",
    "s16p": "16-bit PCM",
    "s24": "24-bit PCM",
    "s32": "32-bit PCM",
    "s32p": "32-bit PCM",
    "float": "32-bit Float",
    "floatp": "32-bit Float",
    "double": "64-bit Float",
}


class WasapiAudioEngine:
    """Wrapper around libmpv configured for bit-perfect Windows WASAPI Exclusive playback."""

    def __init__(
        self,
        wasapi_exclusive: bool = True,
        audio_device: str = "auto",
        gapless: bool = True,
        bit_perfect_volume_lock: bool = False,
        initial_volume: int = 35,
        on_track_end: Optional[Callable[[], None]] = None,
        on_state_change: Optional[Callable[[], None]] = None,
        on_playback_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.wasapi_exclusive = wasapi_exclusive
        self.effective_exclusive = wasapi_exclusive
        self.audio_device = audio_device
        self.gapless = gapless
        self.bit_perfect_volume_lock = bit_perfect_volume_lock
        self.on_track_end = on_track_end
        self.on_state_change = on_state_change
        self.on_playback_error = on_playback_error

        self._player = None
        self._last_warning = ""
        self._recent_logs: Deque[str] = deque(maxlen=12)
        self._is_playing = False
        self._volume = 100 if (wasapi_exclusive and bit_perfect_volume_lock) else max(0, min(100, int(initial_volume)))
        self._last_media_target = ""
        self._last_headers: Optional[Dict[str, str]] = None
        self._exclusive_fallback_attempted = False

        if MPV_AVAILABLE:
            self._init_player()
        else:
            self._last_warning = (
                f"libmpv not loaded ({MPV_IMPORT_ERROR}). "
                "Place libmpv-2.dll beside AuraPlayer.exe or run build_exe.bat."
            )

    def _on_mpv_log(self, loglevel: str, component: str, message: str) -> None:
        msg = (message or "").strip()
        if not msg:
            return
        entry = f"[{loglevel}][{component}] {msg}"
        if loglevel in ("error", "fatal", "warn"):
            self._recent_logs.append(entry)

        lower = msg.lower()
        # Detect WASAPI exclusive lock failure when DAC is held by another Windows app
        is_audio_init_err = (
            loglevel in ("error", "fatal")
            and (
                component.startswith("ao")
                or (component == "cplayer" and "could not open/initialize audio device" in lower)
            )
        )
        if is_audio_init_err:
            if self.effective_exclusive and not self._exclusive_fallback_attempted:
                self._exclusive_fallback_attempted = True
                self.effective_exclusive = False
                self._last_warning = (
                    "DAC in use by another app — fell back to WASAPI Shared Mode. "
                    "Close Chrome/other audio apps and click Apply Audio Settings for Exclusive Mode."
                )
                try:
                    if self._player:
                        resume_pos = self.position_sec
                        self._player["audio-exclusive"] = "no"
                        self._player.command("ao-reload")
                        if self._last_media_target:
                            self._player.play(self._last_media_target)
                            if resume_pos > 1.0:
                                self._player.seek(resume_pos, reference="absolute")
                except Exception:
                    pass
                if self.on_state_change:
                    self.on_state_change()
        elif ("403" in lower or "failed to open" in lower or "tls" in lower) and loglevel in ("error", "fatal"):
            self._last_warning = msg

    def _init_player(self) -> None:
        _force_c_numeric_locale()
        is_windows = sys.platform.startswith("win")
        ao_driver = "wasapi" if is_windows else "auto"
        self.effective_exclusive = bool(is_windows and self.wasapi_exclusive)

        kwargs = {
            "vid": "no",
            "audio_display": "no",
            "ao": ao_driver,
            "audio_exclusive": "yes" if self.effective_exclusive else "no",
            "audio_device": self.audio_device or "auto",
            "gapless_audio": "yes" if self.gapless else "no",
            "replaygain": "no",
            "volume_max": 100,
            "cache": "yes",
            "demuxer_max_bytes": "128MiB",
            "demuxer_max_back_bytes": "64MiB",
            "keep_open": "no",
            "tls_verify": "no",
            "log_handler": self._on_mpv_log,
        }
        try:
            self._player = mpv.MPV(**kwargs)
            self._player.volume = self._volume
            self._attach_observers()
            self._last_warning = ""
            return
        except Exception as exc:
            self._last_warning = f"Exclusive mode init fallback: {exc}"

        try:
            _force_c_numeric_locale()
            self.effective_exclusive = False
            kwargs["audio_exclusive"] = "no"
            self._player = mpv.MPV(**kwargs)
            self._player.volume = self._volume
            self._attach_observers()
            return
        except Exception as exc:
            self._last_warning = f"WASAPI fallback error: {exc}"

        try:
            _force_c_numeric_locale()
            self._player = mpv.MPV(vid="no", audio_display="no", log_handler=self._on_mpv_log)
            self._player.volume = self._volume
            self._attach_observers()
        except Exception as exc:
            self._player = None
            self._last_warning = f"Audio engine failed to initialize: {exc}"

    def _attach_observers(self) -> None:
        if not self._player:
            return

        @self._player.event_callback("end-file")
        def _on_end_file(event):
            try:
                reason = None
                err_code = 0
                if hasattr(event, "as_dict"):
                    try:
                        ev_dict = event.as_dict()
                        reason = ev_dict.get("reason")
                        err_code = ev_dict.get("file_error", 0) or ev_dict.get("error", 0)
                    except Exception:
                        pass
                if reason is None:
                    data = getattr(event, "data", None)
                    if isinstance(data, dict):
                        reason = data.get("reason")
                        err_code = data.get("error", 0) or data.get("file_error", 0)
                    else:
                        reason = getattr(data, "reason", None)
                        err_code = getattr(data, "error", 0)

                if isinstance(reason, bytes):
                    reason = reason.decode("utf-8", errors="ignore")

                # mpv_end_file_reason: 0 / "eof" == natural end of track, 4 / "error" == stream error
                is_eof = (reason == 0) or (isinstance(reason, str) and reason.lower() == "eof")
                is_err = (reason == 4) or (isinstance(reason, str) and reason.lower() == "error")

                if is_eof and self.on_track_end:
                    self._is_playing = False
                    self.on_track_end()
                elif is_err:
                    self._is_playing = False
                    recent = self._recent_logs[-1] if self._recent_logs else f"mpv error code {err_code}"
                    self._last_warning = f"Stream open failed: {recent}"
                    if self.on_playback_error:
                        self.on_playback_error(self._last_warning)
            except Exception as exc:
                self._recent_logs.append(f"[error][end-file] {exc}")

        @self._player.property_observer("pause")
        def _on_pause(_name, value):
            self._is_playing = not bool(value)
            if self.on_state_change:
                self.on_state_change()

    @property
    def available(self) -> bool:
        return self._player is not None

    @property
    def recent_log_text(self) -> str:
        return " | ".join(list(self._recent_logs)[-3:]) if self._recent_logs else "No errors"

    def list_audio_devices(self) -> List[Dict[str, str]]:
        """Return list of WASAPI devices/DACs detected by libmpv."""
        if not self._player:
            return [{"name": "auto", "description": "Default Audio Device (libmpv missing)"}]
        try:
            raw = self._player.audio_device_list or []
            devices = []
            for item in raw:
                name = str(item.get("name", "auto"))
                desc = str(item.get("description", name))
                if sys.platform.startswith("win") and not (name == "auto" or name.startswith("wasapi/")):
                    continue
                devices.append({"name": name, "description": desc})
            return devices or [{"name": "auto", "description": "Auto (Default WASAPI Device)"}]
        except Exception:
            return [{"name": "auto", "description": "Auto (Default WASAPI Device)"}]

    def configure_audio(
        self,
        wasapi_exclusive: bool,
        audio_device: str,
        gapless: bool = True,
        bit_perfect_volume_lock: bool = False,
    ) -> None:
        """Apply WASAPI Exclusive / DAC device settings live without restarting the app."""
        self.wasapi_exclusive = wasapi_exclusive
        self.audio_device = audio_device or "auto"
        self.gapless = gapless
        self.bit_perfect_volume_lock = bit_perfect_volume_lock
        self._exclusive_fallback_attempted = False

        if not self._player:
            return

        is_windows = sys.platform.startswith("win")
        self.effective_exclusive = bool(is_windows and wasapi_exclusive)
        try:
            self._player["audio-exclusive"] = "yes" if self.effective_exclusive else "no"
            self._player["audio-device"] = self.audio_device
            self._player["gapless-audio"] = "yes" if gapless else "no"
            if self.effective_exclusive and bit_perfect_volume_lock:
                self._player.volume = 100
                self._volume = 100
            self._player.command("ao-reload")
            self._last_warning = ""
        except Exception as exc:
            self._last_warning = (
                f"Could not lock device in WASAPI Exclusive mode ({exc}). "
                "Close other apps using the DAC or disable Exclusive Mode."
            )

    def play(self, media_url_or_path: str, http_headers: Optional[Dict[str, str]] = None) -> None:
        if not self._player:
            return
        self._last_media_target = media_url_or_path
        self._last_headers = http_headers
        self._exclusive_fallback_attempted = False
        self._last_warning = ""

        is_remote = media_url_or_path.startswith(("http://", "https://"))
        if is_remote and http_headers:
            ua = http_headers.get("User-Agent") or http_headers.get("user-agent")
            if ua:
                try:
                    self._player["user-agent"] = str(ua)
                except Exception:
                    pass
            ref = http_headers.get("Referer") or http_headers.get("referer")
            if ref:
                try:
                    self._player["referrer"] = str(ref)
                except Exception:
                    pass
            # Strip headers that break libmpv/FFmpeg (User-Agent, Accept-Encoding, Connection)
            blocked = {"user-agent", "accept-encoding", "connection", "host", "referer"}
            safe_lines = [
                f"{k}: {v}"
                for k, v in http_headers.items()
                if k.lower() not in blocked and v
            ]
            try:
                self._player["http-header-fields"] = safe_lines
            except Exception:
                pass
        else:
            try:
                self._player["http-header-fields"] = []
            except Exception:
                pass

        if self.effective_exclusive and self.bit_perfect_volume_lock:
            self._player.volume = 100
            self._player.mute = False
        else:
            self._player.volume = self._volume
            self._player.mute = (self._volume == 0)
        self._player.pause = False
        self._player.play(media_url_or_path)
        self._is_playing = True
        if self.on_state_change:
            self.on_state_change()

    def pause(self) -> None:
        if self._player:
            self._player.pause = True
            self._is_playing = False

    def resume(self) -> None:
        if self._player:
            self._player.pause = False
            self._is_playing = True

    def toggle_play_pause(self) -> bool:
        if not self._player:
            return False
        new_paused = not bool(self._player.pause)
        self._player.pause = new_paused
        self._is_playing = not new_paused
        return self._is_playing

    def stop(self) -> None:
        if self._player:
            self._player.command("stop")
            self._is_playing = False

    def seek(self, seconds: float) -> None:
        if self._player:
            try:
                self._player.seek(max(0.0, float(seconds)), reference="absolute")
            except Exception:
                pass

    def set_volume(self, volume_0_to_100: int) -> None:
        vol = max(0, min(100, int(volume_0_to_100)))
        if self.effective_exclusive and self.bit_perfect_volume_lock:
            vol = 100
        self._volume = vol
        if self._player:
            try:
                self._player.mute = (vol == 0)
                self._player.volume = vol
            except Exception:
                pass

    @property
    def volume(self) -> int:
        return self._volume

    @property
    def is_playing(self) -> bool:
        if not self._player:
            return False
        try:
            return not bool(self._player.pause) and not bool(self._player.core_idle)
        except Exception:
            return self._is_playing

    @property
    def position_sec(self) -> float:
        if not self._player:
            return 0.0
        try:
            pos = self._player.time_pos
            return float(pos) if pos is not None else 0.0
        except Exception:
            return 0.0

    @property
    def duration_sec(self) -> float:
        if not self._player:
            return 0.0
        try:
            dur = self._player.duration
            return float(dur) if dur is not None else 0.0
        except Exception:
            return 0.0

    def get_signal_path(self) -> AudioSignalPath:
        """Read live audio hardware parameters from libmpv for the Signal Path display."""
        path = AudioSignalPath(
            backend="WASAPI" if sys.platform.startswith("win") else "Native",
            exclusive_mode=self.effective_exclusive,
            device_name=self.audio_device,
            warning=self._last_warning,
        )
        if not self._player:
            return path

        try:
            in_params = self._player.audio_params or {}
            out_params = self._player.audio_out_params or {}
            codec = self._player.audio_codec_name or "—"
            bitrate = self._player.audio_bitrate or 0

            in_sr = int(in_params.get("samplerate", 0) or 0)
            out_sr = int(out_params.get("samplerate", 0) or in_sr)
            fmt = str(out_params.get("format") or in_params.get("format") or "")
            bit_depth = _FORMAT_BIT_DEPTH.get(fmt, fmt.upper() if fmt else "—")

            current_dev = self._player.audio_device or self.audio_device
            for dev in self.list_audio_devices():
                if dev["name"] == current_dev:
                    path.device_name = dev["description"]
                    break

            path.codec = str(codec)
            path.source_sample_rate_hz = in_sr
            path.output_sample_rate_hz = out_sr
            path.bit_depth = bit_depth
            path.bitrate_kbps = int(bitrate / 1000) if bitrate else 0
            path.is_bit_perfect = bool(
                self.effective_exclusive
                and in_sr > 0
                and in_sr == out_sr
                and not self._last_warning
            )
        except Exception:
            pass
        return path

    def shutdown(self) -> None:
        if self._player:
            try:
                self._player.terminate()
            except Exception:
                pass
            self._player = None
