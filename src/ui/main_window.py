"""Gemini-inspired Dark Blue-Purple Material 3 main window for AuraPlayer Desktop v2.1."""
from __future__ import annotations

import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.audio.mpv_engine import WasapiAudioEngine
from src.config import ConfigManager
from src.models import PlaybackSnapshot, Playlist, Track
from src.services.local_library import LocalLibraryService
from src.services.spotify_service import SpotifyService
from src.services.ytm_service import YouTubeMusicService
from src.sync.server import SyncCompanionServer
from src.sync.tunnel import QuickTunnelManager
from src.ui.auth_dialogs import SpotifyLoginDialog, YouTubeMusicLoginDialog
from src.ui.theme import (
    apply_windows_titlebar_theme,
    build_material3_qss,
    extract_accent_hex,
)


def _fmt_time(sec: float) -> str:
    sec = max(0, int(sec))
    return f"{sec // 60}:{sec % 60:02d}"


def _rounded_pixmap(pix: QPixmap, size: int = 64, radius: int = 14) -> QPixmap:
    scaled = pix.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x_off = max(0, (scaled.width() - size) // 2)
    y_off = max(0, (scaled.height() - size) // 2)
    cropped = scaled.copy(x_off, y_off, size, size)

    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    return out


class MainWindow(QMainWindow):
    tracks_loaded = Signal(list)
    playlists_loaded = Signal(list)
    artwork_loaded = Signal(bytes)
    remote_command_signal = Signal(str, dict)
    tunnel_url_signal = Signal(str)
    status_toast_signal = Signal(str)
    playback_error_signal = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AuraPlayer v2.1 — Audiophile Material 3 Desktop Player")
        self.resize(1240, 790)

        self.config = ConfigManager()
        self.ytm = YouTubeMusicService(
            self.config.ytm_cookies_path,
            self.config.ytm_headers_path,
            self.config.cache_dir,
        )
        self.spotify = SpotifyService(self.config.spotify_token_path)
        self.local_lib = LocalLibraryService(self.config.settings.local_folders)

        self.engine = WasapiAudioEngine(
            wasapi_exclusive=self.config.settings.wasapi_exclusive,
            audio_device=self.config.settings.audio_device,
            gapless=self.config.settings.gapless_playback,
            bit_perfect_volume_lock=self.config.settings.bit_perfect_volume_lock,
            on_track_end=self._on_engine_track_end,
            on_state_change=self._broadcast_soon,
            on_playback_error=lambda err: self.playback_error_signal.emit(err),
        )

        self.playlists: List[Playlist] = []
        self.current_tracks: List[Track] = []
        self.queue: List[Track] = []
        self.current_index: int = -1
        self._seeking = False
        self._stream_meta_by_id: Dict[str, Dict[str, Any]] = {}
        self._active_video_id: str = ""
        self._cache_fallback_tried_for: str = ""

        docs_dir = Path(__file__).resolve().parents[2] / "docs"
        self.sync_server = SyncCompanionServer(
            port=self.config.settings.sync_server_port,
            pin_getter=lambda: self.config.settings.sync_pin,
            snapshot_getter=self._build_snapshot_dict,
            playlists_getter=lambda: [p.to_dict() for p in self.playlists],
            stream_info_getter=self._resolve_stream_info_for_companion,
            command_handler=lambda action, payload: self.remote_command_signal.emit(action, payload),
            static_docs_dir=docs_dir if docs_dir.exists() else None,
        )
        self.tunnel = QuickTunnelManager(on_url_ready=lambda u: self.tunnel_url_signal.emit(u))

        self._build_ui()
        self._apply_theme()

        self.tracks_loaded.connect(self._render_track_list)
        self.playlists_loaded.connect(self._render_playlists)
        self.artwork_loaded.connect(self._apply_artwork)
        self.remote_command_signal.connect(self._execute_remote_command)
        self.tunnel_url_signal.connect(self._on_tunnel_ready)
        self.status_toast_signal.connect(self._set_status)
        self.playback_error_signal.connect(self._handle_playback_error)

        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick_ui)
        self._timer.start()

        self._refresh_all_libraries()

    # ------------------------------------------------------------------ UI Build
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("MainCanvas")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        nav = QFrame()
        nav.setObjectName("NavRail")
        nav.setFixedWidth(250)
        nav_layout = QVBoxLayout(nav)
        nav_layout.setContentsMargins(16, 22, 16, 18)
        nav_layout.setSpacing(8)

        brand = QLabel("✦  AuraPlayer")
        brand.setObjectName("BrandTitle")
        subtitle = QLabel("WASAPI Exclusive  •  Hi-Res")
        subtitle.setObjectName("Muted")
        nav_layout.addWidget(brand)
        nav_layout.addWidget(subtitle)
        nav_layout.addSpacing(18)

        self.nav_buttons: List[QPushButton] = []
        nav_items = [
            ("✦   Discover && Search", 0),
            ("♫   My Playlists", 1),
            ("◈   Local Lossless (FLAC)", 2),
            ("◎   Online Jam / Mirror", 3),
            ("⚙   Audio && DAC Settings", 4),
        ]
        for label, idx in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("NavBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        nav_layout.addStretch(1)

        self.ytm_btn = QPushButton("Sign in: YouTube Music")
        self.ytm_btn.setObjectName("SidePillBtn")
        self.ytm_btn.setCursor(Qt.PointingHandCursor)
        self.ytm_btn.clicked.connect(self._open_ytm_login)

        self.spotify_btn = QPushButton("Sign in: Spotify")
        self.spotify_btn.setObjectName("SidePillBtn")
        self.spotify_btn.setCursor(Qt.PointingHandCursor)
        self.spotify_btn.clicked.connect(self._open_spotify_login)

        self.theme_btn = QPushButton("Switch to Light Mode")
        self.theme_btn.setObjectName("SidePillBtn")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.clicked.connect(self._toggle_theme)

        nav_layout.addWidget(self.ytm_btn)
        nav_layout.addWidget(self.spotify_btn)
        nav_layout.addWidget(self.theme_btn)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_search_page())
        self.stack.addWidget(self._build_playlists_page())
        self.stack.addWidget(self._build_local_page())
        self.stack.addWidget(self._build_online_jam_page())
        self.stack.addWidget(self._build_audio_settings_page())

        body.addWidget(nav)
        body.addWidget(self.stack, 1)
        root_layout.addLayout(body, 1)

        player_bar = QFrame()
        player_bar.setObjectName("PlayerBar")
        player_bar.setFixedHeight(106)
        pb_layout = QHBoxLayout(player_bar)
        pb_layout.setContentsMargins(20, 12, 20, 12)
        pb_layout.setSpacing(18)

        self.art_label = QLabel("♪")
        self.art_label.setObjectName("ArtBox")
        self.art_label.setFixedSize(64, 64)
        self.art_label.setAlignment(Qt.AlignCenter)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(4)
        self.now_title = QLabel("Nothing playing")
        self.now_title.setObjectName("Subheading")
        self.now_artist = QLabel("Search YouTube Music or open a playlist")
        self.now_artist.setObjectName("Muted")
        self.signal_badge = QLabel("WASAPI Exclusive Ready")
        self.signal_badge.setObjectName("SignalBadge")
        meta_col.addWidget(self.now_title)
        meta_col.addWidget(self.now_artist)
        meta_col.addWidget(self.signal_badge, 0, Qt.AlignLeft)

        center_col = QVBoxLayout()
        center_col.setSpacing(6)
        controls_row = QHBoxLayout()
        controls_row.setAlignment(Qt.AlignCenter)
        controls_row.setSpacing(12)

        prev_btn = QPushButton("⏮")
        prev_btn.setObjectName("CircleBtn")
        prev_btn.setCursor(Qt.PointingHandCursor)
        prev_btn.clicked.connect(self.play_previous)

        self.play_btn = QPushButton("▶  Play")
        self.play_btn.setObjectName("PrimaryBtn")
        self.play_btn.setFixedWidth(112)
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.clicked.connect(self.toggle_play)

        next_btn = QPushButton("⏭")
        next_btn.setObjectName("CircleBtn")
        next_btn.setCursor(Qt.PointingHandCursor)
        next_btn.clicked.connect(self.play_next)

        controls_row.addWidget(prev_btn)
        controls_row.addWidget(self.play_btn)
        controls_row.addWidget(next_btn)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.pos_label = QLabel("0:00")
        self.pos_label.setObjectName("Muted")
        self.seek_slider = QSlider(Qt.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_release)
        self.dur_label = QLabel("0:00")
        self.dur_label.setObjectName("Muted")
        seek_row.addWidget(self.pos_label)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.dur_label)

        center_col.addLayout(controls_row)
        center_col.addLayout(seek_row)

        right_col = QVBoxLayout()
        right_col.setSpacing(6)
        vol_row = QHBoxLayout()
        vol_row.setAlignment(Qt.AlignRight)
        vol_row.setSpacing(8)
        vol_icon = QLabel("🔊")
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(100)
        self.vol_slider.setFixedWidth(115)
        self.vol_slider.valueChanged.connect(self._on_volume_change)
        vol_row.addWidget(vol_icon)
        vol_row.addWidget(self.vol_slider)
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("Muted")
        self.status_label.setAlignment(Qt.AlignRight)
        right_col.addLayout(vol_row)
        right_col.addWidget(self.status_label)

        pb_layout.addWidget(self.art_label)
        pb_layout.addLayout(meta_col, 2)
        pb_layout.addLayout(center_col, 3)
        pb_layout.addLayout(right_col, 1)

        root_layout.addWidget(player_bar)
        self.setCentralWidget(root)
        self._switch_page(0)
        self._update_account_buttons()

    def _build_search_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(16)

        title = QLabel("What would you like to listen to?")
        title.setObjectName("Heading")
        sub = QLabel("Stream highest bitrate from YouTube Music or play local lossless directly to your DAC")
        sub.setObjectName("Muted")
        lay.addWidget(title)
        lay.addWidget(sub)

        bar = QHBoxLayout()
        bar.setSpacing(12)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search songs, artists, or albums on YouTube Music...")
        self.search_input.returnPressed.connect(self._do_search)
        search_btn = QPushButton("Search")
        search_btn.setObjectName("PrimaryBtn")
        search_btn.setCursor(Qt.PointingHandCursor)
        search_btn.clicked.connect(self._do_search)
        bar.addWidget(self.search_input, 1)
        bar.addWidget(search_btn)
        lay.addLayout(bar)

        self.track_list = QListWidget()
        self.track_list.itemDoubleClicked.connect(self._on_track_double_click)
        lay.addWidget(self.track_list, 1)
        return page

    def _build_playlists_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(16)

        top = QHBoxLayout()
        h = QLabel("My Playlists")
        h.setObjectName("Heading")
        refresh_btn = QPushButton("Sync Playlists")
        refresh_btn.setObjectName("PrimaryBtn")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self._refresh_all_libraries)
        top.addWidget(h, 1)
        top.addWidget(refresh_btn)
        lay.addLayout(top)

        self.playlist_status = QLabel("Sign in to YouTube Music or Spotify on the left to sync your playlists.")
        self.playlist_status.setObjectName("Muted")
        lay.addWidget(self.playlist_status)

        split = QHBoxLayout()
        split.setSpacing(16)
        self.playlist_list = QListWidget()
        self.playlist_list.setFixedWidth(300)
        self.playlist_list.itemClicked.connect(self._on_playlist_clicked)

        self.playlist_tracks_list = QListWidget()
        self.playlist_tracks_list.itemDoubleClicked.connect(self._on_playlist_track_double_click)

        split.addWidget(self.playlist_list)
        split.addWidget(self.playlist_tracks_list, 1)
        lay.addLayout(split, 1)
        return page

    def _build_local_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(16)

        top = QHBoxLayout()
        h = QLabel("Local Lossless Library")
        h.setObjectName("Heading")
        add_btn = QPushButton("Add Music Folder")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_local_folder)
        top.addWidget(h, 1)
        top.addWidget(add_btn)
        lay.addLayout(top)

        note = QLabel(
            "FLAC, WAV, ALAC, and Hi-Res PCM files play directly at their native sample rate "
            "and bit depth in WASAPI Exclusive Mode. Imported Spotify/YTM tracks automatically "
            "prefer matching local lossless files."
        )
        note.setWordWrap(True)
        note.setObjectName("Muted")
        lay.addWidget(note)

        self.local_tracks_list = QListWidget()
        self.local_tracks_list.itemDoubleClicked.connect(self._on_local_track_double_click)
        lay.addWidget(self.local_tracks_list, 1)
        return page

    def _build_online_jam_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(16)

        h = QLabel("Online Jam & Work Laptop Mirror")
        h.setObjectName("Heading")
        lay.addWidget(h)

        desc = QLabel(
            "Listen on a restricted work laptop with zero installation. Start the Online Session "
            "here, then open the generated link in Chrome or Edge on your work laptop to listen in "
            "real-time Synced Jam Mode or remote-control your DAC."
        )
        desc.setWordWrap(True)
        desc.setObjectName("Muted")
        lay.addWidget(desc)

        card = QFrame()
        card.setObjectName("Card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(22, 22, 22, 22)
        c_lay.setSpacing(14)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        self.start_sync_btn = QPushButton("Start Online Session Server")
        self.start_sync_btn.setObjectName("PrimaryBtn")
        self.start_sync_btn.setCursor(Qt.PointingHandCursor)
        self.start_sync_btn.clicked.connect(self._toggle_sync_server)

        self.start_tunnel_btn = QPushButton("Launch Free Cloudflare HTTPS Tunnel")
        self.start_tunnel_btn.setCursor(Qt.PointingHandCursor)
        self.start_tunnel_btn.clicked.connect(self._start_cloudflare_tunnel)

        self.regen_pin_btn = QPushButton("New Session PIN")
        self.regen_pin_btn.setCursor(Qt.PointingHandCursor)
        self.regen_pin_btn.clicked.connect(self._regen_pin)

        row1.addWidget(self.start_sync_btn)
        row1.addWidget(self.start_tunnel_btn)
        row1.addWidget(self.regen_pin_btn)
        row1.addStretch(1)
        c_lay.addLayout(row1)

        gh_row = QHBoxLayout()
        gh_row.setSpacing(10)
        gh_row.addWidget(QLabel("GitHub Pages URL:"))
        self.gh_pages_input = QLineEdit(self.config.settings.github_pages_url)
        self.gh_pages_input.setPlaceholderText("https://<your-github-username>.github.io/<repo-name>/")
        self.gh_pages_input.textChanged.connect(self._save_gh_url)
        gh_row.addWidget(self.gh_pages_input, 1)
        c_lay.addLayout(gh_row)

        self.pin_label = QLabel(f"Session PIN: {self.config.settings.sync_pin}")
        self.pin_label.setObjectName("Subheading")
        self.lan_url_input = QLineEdit()
        self.lan_url_input.setReadOnly(True)
        self.tunnel_url_input = QLineEdit()
        self.tunnel_url_input.setReadOnly(True)
        self.tunnel_url_input.setPlaceholderText("Click 'Launch Free Cloudflare HTTPS Tunnel' for internet access...")

        copy_btn = QPushButton("Copy Work Laptop Link")
        copy_btn.setCursor(Qt.PointingHandCursor)
        copy_btn.clicked.connect(self._copy_companion_link)

        self.clients_label = QLabel("Connected work-laptop browsers: 0")
        self.clients_label.setObjectName("Muted")

        c_lay.addWidget(self.pin_label)
        c_lay.addWidget(QLabel("Same-Wi-Fi Direct Link:"))
        c_lay.addWidget(self.lan_url_input)
        c_lay.addWidget(QLabel("Internet / Work Laptop Companion Link:"))
        c_lay.addWidget(self.tunnel_url_input)
        c_lay.addWidget(copy_btn, 0, Qt.AlignLeft)
        c_lay.addWidget(self.clients_label)

        lay.addWidget(card)
        lay.addStretch(1)
        self._refresh_sync_links()
        return page

    def _build_audio_settings_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(16)

        h = QLabel("Audio Engine & WASAPI Exclusive Mode")
        h.setObjectName("Heading")
        lay.addWidget(h)

        card = QFrame()
        card.setObjectName("Card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(22, 22, 22, 22)
        c_lay.setSpacing(14)

        self.exclusive_chk = QCheckBox(
            "Enable WASAPI Exclusive Mode (Bypass Windows Mixer & Resampling — MusicBee style)"
        )
        self.exclusive_chk.setChecked(self.config.settings.wasapi_exclusive)

        self.vol_lock_chk = QCheckBox(
            "Bit-Perfect Volume Lock (Force 100% digital volume; control volume on your DAC/Amp)"
        )
        self.vol_lock_chk.setChecked(self.config.settings.bit_perfect_volume_lock)

        self.gapless_chk = QCheckBox("Enable Gapless Playback")
        self.gapless_chk.setChecked(self.config.settings.gapless_playback)

        dev_row = QHBoxLayout()
        dev_row.setSpacing(10)
        dev_row.addWidget(QLabel("Output Sound Device / USB DAC:"))
        self.device_combo = QComboBox()
        self._populate_devices()
        refresh_dev = QPushButton("Refresh Devices")
        refresh_dev.setCursor(Qt.PointingHandCursor)
        refresh_dev.clicked.connect(self._populate_devices)
        dev_row.addWidget(self.device_combo, 1)
        dev_row.addWidget(refresh_dev)

        apply_btn = QPushButton("Apply Audio Settings")
        apply_btn.setObjectName("PrimaryBtn")
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.clicked.connect(self._apply_audio_settings)

        self.signal_detail_label = QLabel("Signal Path: Waiting for playback...")
        self.signal_detail_label.setWordWrap(True)
        self.signal_detail_label.setObjectName("Muted")

        self.engine_log_label = QLabel("Audio Engine Diagnostics: Ready")
        self.engine_log_label.setWordWrap(True)
        self.engine_log_label.setObjectName("Muted")

        c_lay.addWidget(self.exclusive_chk)
        c_lay.addWidget(self.vol_lock_chk)
        c_lay.addWidget(self.gapless_chk)
        c_lay.addLayout(dev_row)
        c_lay.addWidget(apply_btn, 0, Qt.AlignLeft)
        c_lay.addWidget(self.signal_detail_label)
        c_lay.addWidget(self.engine_log_label)

        lay.addWidget(card)
        lay.addStretch(1)
        return page

    # ------------------------------------------------------------------ Actions
    def _switch_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == idx)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _apply_theme(self) -> None:
        is_dark = self.config.settings.theme_mode != "light"
        qss = build_material3_qss(
            mode="dark" if is_dark else "light",
            accent=self.config.settings.accent_color,
        )
        self.setStyleSheet(qss)
        self.theme_btn.setText("Switch to Light Mode" if is_dark else "Switch to Gemini Dark")
        apply_windows_titlebar_theme(self, is_dark=is_dark)

    def _toggle_theme(self) -> None:
        self.config.settings.theme_mode = (
            "dark" if self.config.settings.theme_mode == "light" else "light"
        )
        self.config.save()
        self._apply_theme()

    def _update_account_buttons(self) -> None:
        self.ytm_btn.setText(
            "YouTube Music: Connected ✓" if self.ytm.is_logged_in else "Sign in: YouTube Music"
        )
        self.spotify_btn.setText(
            "Spotify: Connected ✓" if self.spotify.is_logged_in else "Sign in: Spotify"
        )

    def _open_ytm_login(self) -> None:
        dlg = YouTubeMusicLoginDialog(self)
        dlg.cookies_captured.connect(self._on_ytm_cookies)
        dlg.raw_headers_captured.connect(self._on_ytm_raw_headers)
        dlg.exec()

    def _on_ytm_cookies(self, cookies: List[Dict]) -> None:
        ok, msg = self.ytm.save_browser_cookies(cookies)
        self._update_account_buttons()
        self._set_status(msg)
        if not ok:
            QMessageBox.warning(self, "YouTube Music Sign-In", msg)
            return
        self._refresh_all_libraries()

    def _on_ytm_raw_headers(self, raw_headers: str) -> None:
        ok, msg = self.ytm.save_raw_browser_headers(raw_headers)
        self._update_account_buttons()
        self._set_status(msg)
        if not ok:
            QMessageBox.warning(self, "YouTube Music Headers", msg)
            return
        self._refresh_all_libraries()

    def _open_spotify_login(self) -> None:
        dlg = SpotifyLoginDialog(self)
        dlg.token_captured.connect(self._on_spotify_token)
        dlg.exec()

    def _on_spotify_token(self, token: str, expires_in: int) -> None:
        self.spotify.save_access_token(token, expires_in)
        self._update_account_buttons()
        self._set_status("Spotify connected! Importing playlists...")
        self._refresh_all_libraries()

    def _populate_devices(self) -> None:
        self.device_combo.clear()
        saved = self.config.settings.audio_device
        selected_idx = 0
        for i, dev in enumerate(self.engine.list_audio_devices()):
            self.device_combo.addItem(dev["description"], dev["name"])
            if dev["name"] == saved:
                selected_idx = i
        self.device_combo.setCurrentIndex(selected_idx)

    def _apply_audio_settings(self) -> None:
        excl = self.exclusive_chk.isChecked()
        lock = self.vol_lock_chk.isChecked()
        gap = self.gapless_chk.isChecked()
        dev = self.device_combo.currentData() or "auto"

        self.config.settings.wasapi_exclusive = excl
        self.config.settings.bit_perfect_volume_lock = lock
        self.config.settings.gapless_playback = gap
        self.config.settings.audio_device = dev
        self.config.save()

        self.engine.configure_audio(excl, dev, gap, lock)
        if excl and lock:
            self.vol_slider.setValue(100)
        self._set_status("Audio engine updated (" + ("WASAPI Exclusive" if excl else "Shared") + ")")

    def _add_local_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Lossless Music Folder")
        if not folder:
            return
        if folder not in self.config.settings.local_folders:
            self.config.settings.local_folders.append(folder)
            self.config.save()
        self._refresh_all_libraries()

    def _refresh_all_libraries(self) -> None:
        def _worker():
            self.local_lib.scan(self.config.settings.local_folders)
            pls: List[Playlist] = [self.local_lib.get_playlist()]
            if self.ytm.is_logged_in:
                ytm_pls = self.ytm.get_user_playlists()
                pls.extend(ytm_pls)
                if self.ytm.last_error:
                    self.status_toast_signal.emit(self.ytm.last_error)
            if self.spotify.is_logged_in:
                pls.extend(self.spotify.get_user_playlists())
            self.playlists_loaded.emit(pls)

        threading.Thread(target=_worker, daemon=True).start()

    def _render_playlists(self, playlists: List[Playlist]) -> None:
        self.playlists = playlists
        self.playlist_list.clear()
        for pl in playlists:
            badge = {"ytm": "[YTM]", "spotify": "[Spotify]", "local": "[Local]"}.get(pl.source, "")
            item = QListWidgetItem(f"{badge}  {pl.name}")
            item.setData(Qt.UserRole, pl.id)
            self.playlist_list.addItem(item)

        if self.ytm.last_error:
            self.playlist_status.setText(self.ytm.last_error)
        else:
            ytm_count = sum(1 for p in playlists if p.source == "ytm")
            sp_count = sum(1 for p in playlists if p.source == "spotify")
            self.playlist_status.setText(
                f"Synced: {ytm_count} YouTube Music playlists  •  {sp_count} Spotify playlists  •  "
                f"{len(self.local_lib.tracks)} local files"
            )

        self.local_tracks_list.clear()
        for t in self.local_lib.tracks:
            fmt = f"{t.codec} {t.sample_rate_hz / 1000:.1f}kHz/{t.bit_depth}bit" if t.sample_rate_hz else t.codec
            self.local_tracks_list.addItem(f"{t.title} — {t.artist}   [{fmt}]")

    def _on_playlist_clicked(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.UserRole)
        pl = next((p for p in self.playlists if p.id == pid), None)
        if not pl:
            return
        self._set_status(f"Loading {pl.name}...")

        def _load():
            if pl.source == "local":
                tracks = self.local_lib.tracks
            elif pl.source == "ytm":
                tracks = self.ytm.get_playlist_tracks(pl.id)
            elif pl.source == "spotify":
                tracks = self.spotify.get_playlist_tracks(pl.id)
            else:
                tracks = []
            pl.tracks = tracks
            self.current_tracks = tracks
            self.tracks_loaded.emit(tracks)

        threading.Thread(target=_load, daemon=True).start()

    def _do_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            return
        self._set_status(f"Searching YouTube Music for '{q}'...")

        def _worker():
            tracks = self.ytm.search_tracks(q, limit=25)
            self.current_tracks = tracks
            self.tracks_loaded.emit(tracks)

        threading.Thread(target=_worker, daemon=True).start()

    def _render_track_list(self, tracks: List[Track]) -> None:
        target = self.playlist_tracks_list if self.stack.currentIndex() == 1 else self.track_list
        target.clear()
        for t in tracks:
            dur = _fmt_time(t.duration_sec) if t.duration_sec else ""
            target.addItem(f"{t.title} — {t.artist}   {dur}")
        self._set_status(f"Loaded {len(tracks)} tracks")

    def _on_track_double_click(self, _item) -> None:
        idx = self.track_list.currentRow()
        if 0 <= idx < len(self.current_tracks):
            self.play_queue(self.current_tracks, idx)

    def _on_playlist_track_double_click(self, _item) -> None:
        idx = self.playlist_tracks_list.currentRow()
        if 0 <= idx < len(self.current_tracks):
            self.play_queue(self.current_tracks, idx)

    def _on_local_track_double_click(self, _item) -> None:
        idx = self.local_tracks_list.currentRow()
        if 0 <= idx < len(self.local_lib.tracks):
            self.play_queue(self.local_lib.tracks, idx)

    # ------------------------------------------------------------------ Playback
    def play_queue(self, tracks: List[Track], start_index: int = 0) -> None:
        self.queue = list(tracks)
        self.current_index = start_index
        self._play_current_track()

    def _play_current_track(self) -> None:
        if not (0 <= self.current_index < len(self.queue)):
            return
        track = self.queue[self.current_index]
        self.now_title.setText(track.title)
        self.now_artist.setText(track.display_artist_album)
        self._set_status(f"Resolving highest bitrate for {track.title}...")
        self._active_video_id = ""
        self._cache_fallback_tried_for = ""

        if track.artwork_url:
            threading.Thread(target=self._fetch_artwork, args=(track.artwork_url,), daemon=True).start()

        def _resolve_and_play():
            try:
                if track.source == "local":
                    self._stream_meta_by_id[track.id] = {"type": "local", "path": track.source_uri}
                    self.engine.play(track.source_uri)
                    self.status_toast_signal.emit(f"Playing lossless: {track.title}")
                    self._broadcast_soon()
                    return

                local_hit = self.local_lib.match_local_lossless(track.title, track.artist)
                if local_hit:
                    self._stream_meta_by_id[track.id] = {"type": "local", "path": local_hit.source_uri}
                    self.engine.play(local_hit.source_uri)
                    self.status_toast_signal.emit(f"Matched local lossless: {local_hit.codec}")
                    self._broadcast_soon()
                    return

                video_id = track.source_uri
                if track.source == "spotify":
                    match = self.ytm.find_best_match(track.title, track.artist)
                    if not match:
                        self.status_toast_signal.emit(f"No stream match found for {track.title}")
                        return
                    video_id = match.source_uri

                self._active_video_id = video_id
                stream_url, meta = self.ytm.resolve_highest_bitrate_stream(video_id)
                track.resolved_stream_url = stream_url
                track.codec = meta.get("codec", "")
                track.bitrate_kbps = meta.get("bitrate_kbps", 0)
                track.sample_rate_hz = meta.get("sample_rate_hz", 0)
                if meta.get("duration_sec"):
                    track.duration_sec = meta["duration_sec"]

                if meta.get("is_local_cache"):
                    self._stream_meta_by_id[track.id] = {"type": "local", "path": stream_url}
                    self.engine.play(stream_url)
                    self.status_toast_signal.emit(f"Playing cached audio: {track.title}")
                else:
                    self._stream_meta_by_id[track.id] = {
                        "type": "remote",
                        "url": stream_url,
                        "headers": meta.get("http_headers") or {},
                    }
                    self.engine.play(stream_url, http_headers=meta.get("http_headers"))
                    self.status_toast_signal.emit(
                        f"Streaming {track.codec.upper()} {track.bitrate_kbps} kbps"
                    )
                self._broadcast_soon()
            except Exception as exc:
                self.status_toast_signal.emit(f"Playback error: {exc}")

        threading.Thread(target=_resolve_and_play, daemon=True).start()

    def _handle_playback_error(self, err_msg: str) -> None:
        """If direct remote HTTPS playback fails (e.g. YouTube 403), cache via yt-dlp and play locally."""
        vid = self._active_video_id
        if vid and self._cache_fallback_tried_for != vid:
            self._cache_fallback_tried_for = vid
            self._set_status("Direct stream blocked — buffering track locally via yt-dlp...")

            def _cache_and_play():
                try:
                    local_path = self.ytm.download_audio_to_cache(vid)
                    if 0 <= self.current_index < len(self.queue):
                        t = self.queue[self.current_index]
                        self._stream_meta_by_id[t.id] = {"type": "local", "path": str(local_path)}
                    self.engine.play(str(local_path))
                    self.status_toast_signal.emit("Playing buffered audio via WASAPI")
                    self._broadcast_soon()
                except Exception as exc:
                    self.status_toast_signal.emit(f"Playback failed: {exc}")

            threading.Thread(target=_cache_and_play, daemon=True).start()
        else:
            self._set_status(err_msg)

    def _fetch_artwork(self, url: str) -> None:
        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code == 200:
                self.artwork_loaded.emit(resp.content)
        except Exception:
            pass

    def _apply_artwork(self, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            self.art_label.setPixmap(_rounded_pixmap(pix, size=64, radius=14))
            if self.config.settings.dynamic_color_from_art:
                self.config.settings.accent_color = extract_accent_hex(data)
                self._apply_theme()

    def toggle_play(self) -> None:
        playing = self.engine.toggle_play_pause()
        self.play_btn.setText("⏸  Pause" if playing else "▶  Play")
        self._broadcast_soon()

    def play_next(self) -> None:
        if self.queue and self.current_index + 1 < len(self.queue):
            self.current_index += 1
            self._play_current_track()

    def play_previous(self) -> None:
        if self.engine.position_sec > 3.0:
            self.engine.seek(0)
        elif self.queue and self.current_index > 0:
            self.current_index -= 1
            self._play_current_track()

    def _on_engine_track_end(self) -> None:
        QTimer.singleShot(0, self.play_next)

    def _on_seek_release(self) -> None:
        self._seeking = False
        dur = self.engine.duration_sec
        if dur > 0:
            target = (self.seek_slider.value() / 1000.0) * dur
            self.engine.seek(target)
            self._broadcast_soon()

    def _on_volume_change(self, val: int) -> None:
        self.engine.set_volume(val)
        self._broadcast_soon()

    def _tick_ui(self) -> None:
        pos = self.engine.position_sec
        dur = self.engine.duration_sec
        self.pos_label.setText(_fmt_time(pos))
        self.dur_label.setText(_fmt_time(dur))
        if not self._seeking and dur > 0:
            self.seek_slider.setValue(int((pos / dur) * 1000))
        self.play_btn.setText("⏸  Pause" if self.engine.is_playing else "▶  Play")

        sig = self.engine.get_signal_path()
        self.signal_badge.setText(sig.summary_badge())
        detail = (
            f"Device: {sig.device_name} | Mode: {'WASAPI Exclusive' if sig.exclusive_mode else 'WASAPI Shared'} | "
            f"Input: {sig.source_sample_rate_hz} Hz -> Output: {sig.output_sample_rate_hz} Hz ({sig.bit_depth}) | "
            f"Bit-Perfect: {'YES ✓' if sig.is_bit_perfect else 'No / Resampled'}"
        )
        if sig.warning:
            detail += f"\nNotice: {sig.warning}"
        self.signal_detail_label.setText(detail)
        self.engine_log_label.setText(f"Audio Engine Log: {self.engine.recent_log_text}")
        self.clients_label.setText(f"Connected work-laptop browsers: {self.sync_server.connected_count}")

    # ------------------------------------------------------------------ Online Sync / Jam
    def _toggle_sync_server(self) -> None:
        if not self.sync_server.running:
            self.sync_server.start()
            self.start_sync_btn.setText("Stop Online Session Server")
            self._set_status(f"Online Session Server running on port {self.config.settings.sync_server_port}")
        else:
            self.tunnel.stop()
            self.sync_server.stop()
            self.start_sync_btn.setText("Start Online Session Server")
            self._set_status("Online Session Server stopped")
        self._refresh_sync_links()

    def _start_cloudflare_tunnel(self) -> None:
        if not self.sync_server.running:
            self._toggle_sync_server()
        ok = self.tunnel.start(self.config.settings.sync_server_port)
        if not ok:
            QMessageBox.information(self, "Cloudflare Tunnel", self.tunnel.last_error)
        else:
            self._set_status("Starting Cloudflare HTTPS Quick Tunnel...")

    def _on_tunnel_ready(self, url: str) -> None:
        self._refresh_sync_links()
        self._set_status("Online Tunnel Ready! Copy link for your work laptop.")

    def _regen_pin(self) -> None:
        pin = self.config.regenerate_pin()
        self.pin_label.setText(f"Session PIN: {pin}")
        self._refresh_sync_links()

    def _save_gh_url(self, text: str) -> None:
        self.config.settings.github_pages_url = text.strip()
        self.config.save()
        self._refresh_sync_links()

    def _refresh_sync_links(self) -> None:
        pin = self.config.settings.sync_pin
        lan_ip = SyncCompanionServer.get_lan_ip()
        lan_base = f"http://{lan_ip}:{self.config.settings.sync_server_port}"
        self.lan_url_input.setText(f"{lan_base}/?host={urllib.parse.quote(lan_base)}&pin={pin}")

        if self.tunnel.public_url:
            gh = self.config.settings.github_pages_url.rstrip("/")
            if gh:
                link = f"{gh}/?host={urllib.parse.quote(self.tunnel.public_url)}&pin={pin}"
            else:
                link = f"{self.tunnel.public_url}/?host={urllib.parse.quote(self.tunnel.public_url)}&pin={pin}"
            self.tunnel_url_input.setText(link)
        else:
            self.tunnel_url_input.clear()

    def _copy_companion_link(self) -> None:
        url = self.tunnel_url_input.text().strip() or self.lan_url_input.text().strip()
        if url:
            QApplication.clipboard().setText(url)
            self._set_status("Work laptop link copied to clipboard!")

    def _build_snapshot_dict(self) -> Dict[str, Any]:
        cur = self.queue[self.current_index] if (0 <= self.current_index < len(self.queue)) else None
        snap = PlaybackSnapshot(
            is_playing=self.engine.is_playing,
            position_sec=self.engine.position_sec,
            duration_sec=self.engine.duration_sec or (cur.duration_sec if cur else 0.0),
            volume=self.engine.volume,
            current_index=self.current_index,
            current_track=cur,
            queue=self.queue[:100],
            signal_path=self.engine.get_signal_path(),
            server_timestamp=time.time(),
        )
        return snap.to_dict()

    def _resolve_stream_info_for_companion(self, track_id: str) -> Optional[Dict[str, Any]]:
        if track_id in self._stream_meta_by_id:
            return self._stream_meta_by_id[track_id]
        t = next((x for x in self.queue if x.id == track_id), None)
        if not t:
            return None
        if t.source == "local":
            return {"type": "local", "path": t.source_uri}
        vid = t.source_uri
        if t.source == "spotify":
            m = self.ytm.find_best_match(t.title, t.artist)
            if not m:
                return None
            vid = m.source_uri
        url, meta = self.ytm.resolve_highest_bitrate_stream(vid)
        if meta.get("is_local_cache"):
            info = {"type": "local", "path": url}
        else:
            info = {"type": "remote", "url": url, "headers": meta.get("http_headers") or {}}
        self._stream_meta_by_id[track_id] = info
        return info

    def _execute_remote_command(self, action: str, payload: Dict[str, Any]) -> None:
        if action == "toggle":
            self.toggle_play()
        elif action == "play":
            self.engine.resume()
        elif action == "pause":
            self.engine.pause()
        elif action == "next":
            self.play_next()
        elif action == "prev":
            self.play_previous()
        elif action == "seek":
            self.engine.seek(float(payload.get("position_sec", 0)))
        elif action == "play_index":
            idx = int(payload.get("index", 0))
            if 0 <= idx < len(self.queue):
                self.current_index = idx
                self._play_current_track()
        elif action == "volume":
            self.vol_slider.setValue(int(payload.get("volume", 100)))
        self._broadcast_soon()

    def _broadcast_soon(self) -> None:
        if self.sync_server.running:
            self.sync_server.broadcast_state()

    def _set_status(self, msg: str) -> None:
        self.status_label.setText(msg)

    def closeEvent(self, event) -> None:
        self.tunnel.stop()
        self.sync_server.stop()
        self.engine.shutdown()
        super().closeEvent(event)
