"""Cloudflare Quick Tunnel helper so restricted work laptops can connect over HTTPS."""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable, Optional


TRYCF_RE = re.compile(r"(https://[a-zA-Z0-9-]+\.trycloudflare\.com)")


class QuickTunnelManager:
    def __init__(self, on_url_ready: Optional[Callable[[str], None]] = None) -> None:
        self.on_url_ready = on_url_ready
        self._proc: Optional[subprocess.Popen] = None
        self.public_url: str = ""
        self.last_error: str = ""

    @staticmethod
    def find_cloudflared() -> Optional[str]:
        found = shutil.which("cloudflared")
        if found:
            return found
        local_bin = Path.cwd() / "cloudflared.exe"
        return str(local_bin) if local_bin.exists() else None

    def start(self, port: int) -> bool:
        self.stop()
        binary = self.find_cloudflared()
        if not binary:
            self.last_error = (
                "cloudflared.exe not found. Install via `winget install Cloudflare.cloudflared` "
                "or use Local Wi-Fi IP mode."
            )
            return False

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self._proc = subprocess.Popen(
                [binary, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=creationflags,
            )
        except Exception as exc:
            self.last_error = str(exc)
            return False

        self.last_error = ""
        thread = threading.Thread(target=self._watch_output, daemon=True)
        thread.start()
        return True

    def _watch_output(self) -> None:
        if not self._proc or not self._proc.stdout:
            return
        for line in self._proc.stdout:
            match = TRYCF_RE.search(line)
            if match:
                self.public_url = match.group(1)
                if self.on_url_ready:
                    self.on_url_ready(self.public_url)
                break

    def stop(self) -> None:
        if self._proc:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None
        self.public_url = ""
