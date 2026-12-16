"""Embedded QtWebEngine sign-in dialogs for YouTube Music and Spotify.

v2.1: Includes a reliable 'Paste Request Headers (Backup)' dialog option for YouTube Music
in case Google blocks embedded WebEngine sign-in or the user has a Brand Account.
"""
from __future__ import annotations

from typing import Dict

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

try:
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PySide6.QtWebEngineWidgets import QWebEngineView
    WEBENGINE_AVAILABLE = True
except Exception:
    WEBENGINE_AVAILABLE = False


class PasteHeadersDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Paste YouTube Music Request Headers")
        self.resize(680, 460)
        self.headers_text = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(12)

        guide = QLabel(
            "In Chrome/Edge: open music.youtube.com (signed in) -> press F12 -> Network tab -> "
            "filter by 'browse' -> click a POST browse request -> Request Headers -> "
            "copy from 'accept: */*' to the end and paste below:"
        )
        guide.setWordWrap(True)
        lay.addWidget(guide)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Paste raw Request Headers here (must include cookie & x-goog-authuser)...")
        lay.addWidget(self.editor, 1)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Import Headers")
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.clicked.connect(self._accept_headers)
        row.addWidget(cancel_btn)
        row.addWidget(ok_btn)
        lay.addLayout(row)

    def _accept_headers(self) -> None:
        txt = self.editor.toPlainText().strip()
        if not txt:
            return
        self.headers_text = txt
        self.accept()


class YouTubeMusicLoginDialog(QDialog):
    cookies_captured = Signal(list)
    raw_headers_captured = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sign in to YouTube Music")
        self.resize(1020, 740)
        self._cookies: Dict[str, Dict] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        self.info_label = QLabel(
            "1) Sign in to your Google account below until your YouTube Music Library loads.\n"
            "2) Click 'Complete Sign-In' (or use 'Paste Headers' if Google blocks embedded login)."
        )
        self.info_label.setWordWrap(True)

        paste_btn = QPushButton("Paste Headers (Backup)")
        paste_btn.clicked.connect(self._open_paste_headers)

        done_btn = QPushButton("Complete Sign-In")
        done_btn.setObjectName("PrimaryBtn")
        done_btn.clicked.connect(self._finish)

        header.addWidget(self.info_label, 1)
        header.addWidget(paste_btn)
        header.addWidget(done_btn)
        layout.addLayout(header)

        if WEBENGINE_AVAILABLE:
            self.web = QWebEngineView(self)
            profile = QWebEngineProfile("AuraPlayerYTM", self)
            profile.setHttpUserAgent(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
            store = profile.cookieStore()
            store.cookieAdded.connect(self._on_cookie_added)
            store.loadAllCookies()
            self.web.setPage(QWebEnginePage(profile, self.web))
            self.web.setUrl(QUrl("https://music.youtube.com/"))
            layout.addWidget(self.web, 1)
        else:
            layout.addWidget(QLabel("PySide6-Addons (QtWebEngine) is not installed."))

    def _on_cookie_added(self, cookie) -> None:
        domain = cookie.domain()
        if "youtube.com" not in domain and "google.com" not in domain:
            return
        name = bytes(cookie.name()).decode("utf-8", errors="ignore")
        value = bytes(cookie.value()).decode("utf-8", errors="ignore")
        key = f"{domain}:{name}"
        self._cookies[key] = {
            "domain": domain,
            "path": cookie.path() or "/",
            "secure": cookie.isSecure(),
            "expiry": cookie.expirationDate().toSecsSinceEpoch() if cookie.expirationDate().isValid() else 0,
            "name": name,
            "value": value,
        }

    def _open_paste_headers(self) -> None:
        dlg = PasteHeadersDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.headers_text:
            self.raw_headers_captured.emit(dlg.headers_text)
            self.accept()

    def _finish(self) -> None:
        has_yt_auth = any(
            "youtube.com" in c.get("domain", "")
            and c.get("name") in ("__Secure-3PAPISID", "SAPISID")
            for c in self._cookies.values()
        )
        if not has_yt_auth:
            QMessageBox.warning(
                self,
                "Sign-In Not Detected Yet",
                "YouTube Music login cookies (__Secure-3PAPISID / SAPISID) were not found yet.\n\n"
                "Please sign in inside the window until your YouTube Music homepage loads, "
                "or click 'Paste Headers (Backup)' to import your Chrome/Edge session directly.",
            )
            return
        self.cookies_captured.emit(list(self._cookies.values()))
        self.accept()


class SpotifyLoginDialog(QDialog):
    token_captured = Signal(str, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sign in to Spotify")
        self.resize(980, 720)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        header = QHBoxLayout()
        info = QLabel(
            "Sign in to Spotify below. Once your Spotify home page opens, "
            "click 'Import Spotify Session'."
        )
        info.setWordWrap(True)
        done_btn = QPushButton("Import Spotify Session")
        done_btn.setObjectName("PrimaryBtn")
        done_btn.clicked.connect(self._extract_web_token)
        header.addWidget(info, 1)
        header.addWidget(done_btn)
        layout.addLayout(header)

        if WEBENGINE_AVAILABLE:
            self.web = QWebEngineView(self)
            profile = QWebEngineProfile("AuraPlayerSpotify", self)
            self.web.setPage(QWebEnginePage(profile, self.web))
            self.web.setUrl(QUrl("https://open.spotify.com/"))
            layout.addWidget(self.web, 1)
        else:
            layout.addWidget(QLabel("PySide6-Addons (QtWebEngine) is not installed."))

    def _extract_web_token(self) -> None:
        if not WEBENGINE_AVAILABLE:
            self.reject()
            return
        js = """
        (function() {
            try {
                const el = document.getElementById('session');
                if (el) {
                    const parsed = JSON.parse(el.textContent);
                    if (parsed && parsed.accessToken) return parsed.accessToken;
                }
            } catch (e) {}
            return '';
        })();
        """
        self.web.page().runJavaScript(js, self._on_js_result)

    def _on_js_result(self, token: str) -> None:
        if token:
            self.token_captured.emit(str(token), 3600)
            self.accept()
