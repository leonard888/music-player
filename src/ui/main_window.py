"""Gemini-inspired Dark Blue-Purple Material 3 main window for AuraPlayer Desktop v2.2."""
from __future__ import annotations

import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests
from PySide6.QtCore import QPoint, QSize, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.audio.mpv_engine import WasapiAudioEngine
from src.config import ConfigManager, ListeningHistoryStore
from src.models import PlaybackSnapshot, Playlist, Track
from src.queue_manager import PlaybackQueueManager
from src.services.local_library import LocalLibraryService
from src.services.spotify_service import SpotifyService
from src.services.ytm_service import YouTubeMusicService
from src.sync.server import SyncCompanionServer
from src.sync.tunnel import QuickTunnelManager
from src.ui.auth_dialogs import SpotifyLoginDialog, YouTubeMusicLoginDialog
from src.ui.icons import (
    icon_broadcast,
    icon_disc,
    icon_home,
    icon_music_note,
    icon_next,
    icon_pause,
    icon_play,
    icon_play_next,
    icon_prev,
    icon_queue,
    icon_repeat,
    icon_search,
    icon_shuffle,
    icon_sliders,
    icon_volume,
)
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


class TrackRowWidget(QWidget):
    """Polished two-line track row with duration and a one-click Play Next action."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        duration_text: str = "",
        action_label: str = "Play Next",
        on_action: Optional[Callable[[], None]] = None,
        action_icon_color: str = "#C7D6FF",
        is_remove: bool = False,
    ) -> None:
        super().__init__()
        self.setAttribute(Qt.WA_TranslucentBackground)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(12)
        lay.setAlignment(Qt.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        t_lbl = QLabel(title)
        t_lbl.setObjectName("TrackTitle")
        t_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        m_lbl = QLabel(subtitle)
        m_lbl.setObjectName("TrackMeta")
        m_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text_col.addWidget(t_lbl)
        text_col.addWidget(m_lbl)

        lay.addLayout(text_col, 1)

        if duration_text:
            d_lbl = QLabel(duration_text)
            d_lbl.setObjectName("TrackDur")
            lay.addWidget(d_lbl)

        if on_action is not None:
            if is_remove:
                btn = QPushButton("×")
                btn.setObjectName("RowDangerBtn")
                btn.setToolTip("Remove from Up Next")
            else:
                btn = QPushButton(f" {action_label}")
                btn.setObjectName("RowActionBtn")
                btn.setIcon(icon_play_next(14, action_icon_color))
                btn.setIconSize(QSize(14, 14))
                btn.setToolTip("Play this track next (outside current playlist)")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _=False: on_action())
            lay.addWidget(btn, 0, Qt.AlignVCenter)


class TrackCardWidget(QFrame):
    """Square album-art card for Home: art/title play the song; hovering/clicking artist opens Artist Page."""

    def __init__(
        self,
        track: Track,
        on_play: Callable[[Track], None],
        on_open_artist: Callable[[str, str], None],
        on_play_next: Callable[[Track], None],
        on_add_up_next: Callable[[Track], None],
    ) -> None:
        super().__init__()
        self.track = track
        self._on_play = on_play
        self._on_open_artist = on_open_artist
        self._on_play_next = on_play_next
        self._on_add_up_next = on_add_up_next

        self.setObjectName("TrackCard")
        self.setFixedSize(172, 228)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(6)

        self.art_btn = QPushButton("♪")
        self.art_btn.setObjectName("CardArtBtn")
        self.art_btn.setCursor(Qt.PointingHandCursor)
        self.art_btn.setToolTip(f"Play {track.title}")
        self.art_btn.clicked.connect(lambda _=False: self._on_play(self.track))

        title_text = track.title if len(track.title) <= 22 else track.title[:21].rstrip() + "…"
        self.title_btn = QPushButton(title_text)
        self.title_btn.setObjectName("CardTitleBtn")
        self.title_btn.setCursor(Qt.PointingHandCursor)
        self.title_btn.setToolTip(f"Play {track.title}")
        self.title_btn.clicked.connect(lambda _=False: self._on_play(self.track))

        artist_text = track.artist if len(track.artist) <= 24 else track.artist[:23].rstrip() + "…"
        self.artist_btn = QPushButton(artist_text)
        self.artist_btn.setObjectName("ArtistLinkBtn")
        self.artist_btn.setCursor(Qt.PointingHandCursor)
        self.artist_btn.setToolTip(f"Go to artist: {track.artist}")
        self.artist_btn.clicked.connect(
            lambda _=False: self._on_open_artist(self.track.artist, self.track.artist_id)
        )

        lay.addWidget(self.art_btn, 0, Qt.AlignHCenter)
        lay.addWidget(self.title_btn)
        lay.addWidget(self.artist_btn)

    def set_artwork_bytes(self, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            rounded = _rounded_pixmap(pix, size=144, radius=12)
            self.art_btn.setText("")
            self.art_btn.setIcon(QIcon(rounded))
            self.art_btn.setIconSize(QSize(144, 144))

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        act_play = QAction("Play Now (Start Radio Mix)", self)
        act_artist = QAction(f"Go to Artist: {self.track.artist}", self)
        act_next = QAction("Play Next (Outside Playlist)", self)
        act_append = QAction("Add to End of Up Next", self)
        act_play.triggered.connect(lambda: self._on_play(self.track))
        act_artist.triggered.connect(
            lambda: self._on_open_artist(self.track.artist, self.track.artist_id)
        )
        act_next.triggered.connect(lambda: self._on_play_next(self.track))
        act_append.triggered.connect(lambda: self._on_add_up_next(self.track))
        menu.addAction(act_play)
        menu.addAction(act_artist)
        menu.addSeparator()
        menu.addAction(act_next)
        menu.addAction(act_append)
        menu.exec(event.globalPos())


class CollectionCardWidget(QFrame):
    """Square cover card for an artist's Album, Single, or Playlist."""

    def __init__(self, collection: Playlist, on_open: Callable[[Playlist], None]) -> None:
        super().__init__()
        self.collection = collection
        self._on_open = on_open

        self.setObjectName("TrackCard")
        self.setFixedSize(172, 228)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(6)

        self.art_btn = QPushButton("♫")
        self.art_btn.setObjectName("CardArtBtn")
        self.art_btn.setCursor(Qt.PointingHandCursor)
        self.art_btn.setToolTip(f"Open {collection.name}")
        self.art_btn.clicked.connect(lambda _=False: self._on_open(self.collection))

        name_txt = collection.name if len(collection.name) <= 22 else collection.name[:21].rstrip() + "…"
        self.title_btn = QPushButton(name_txt)
        self.title_btn.setObjectName("CardTitleBtn")
        self.title_btn.setCursor(Qt.PointingHandCursor)
        self.title_btn.setToolTip(collection.name)
        self.title_btn.clicked.connect(lambda _=False: self._on_open(self.collection))

        meta_lbl = QLabel(collection.description or "Playlist")
        meta_lbl.setObjectName("TrackMeta")
        meta_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        lay.addWidget(self.art_btn, 0, Qt.AlignHCenter)
        lay.addWidget(self.title_btn)
        lay.addWidget(meta_lbl)

    def set_artwork_bytes(self, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            rounded = _rounded_pixmap(pix, size=144, radius=12)
            self.art_btn.setText("")
            self.art_btn.setIcon(QIcon(rounded))
            self.art_btn.setIconSize(QSize(144, 144))


class MainWindow(QMainWindow):
    search_tracks_loaded = Signal(list)
    playlist_tracks_loaded = Signal(list)
    playlists_loaded = Signal(list)
    artwork_loaded = Signal(bytes)
    card_artwork_loaded = Signal(str, bytes)
    home_data_loaded = Signal(dict)
    suggestions_loaded = Signal(int, list)
    artist_page_loaded = Signal(int, dict)
    artist_collection_loaded = Signal(int, object, list)
    remote_command_signal = Signal(str, dict)
    tunnel_url_signal = Signal(str)
    status_toast_signal = Signal(str)
    playback_error_signal = Signal(str)
    track_ended_signal = Signal()
    radio_tracks_loaded = Signal(int, list)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("AuraPlayer v2.2 — Audiophile Material 3 Desktop Player")
        self.resize(1260, 800)

        self.config = ConfigManager()
        self.history = ListeningHistoryStore(self.config.history_path)
        self.ytm = YouTubeMusicService(
            self.config.ytm_cookies_path,
            self.config.ytm_headers_path,
            self.config.cache_dir,
        )
        self.spotify = SpotifyService(self.config.spotify_token_path)
        self.local_lib = LocalLibraryService(self.config.settings.local_folders)

        self.qm = PlaybackQueueManager()
        self.engine = WasapiAudioEngine(
            wasapi_exclusive=self.config.settings.wasapi_exclusive,
            audio_device=self.config.settings.audio_device,
            gapless=self.config.settings.gapless_playback,
            bit_perfect_volume_lock=self.config.settings.bit_perfect_volume_lock,
            initial_volume=self.config.settings.volume,
            on_track_end=self._on_engine_track_end,
            on_state_change=self._broadcast_soon,
            on_playback_error=lambda err: self.playback_error_signal.emit(err),
        )

        self.playlists: List[Playlist] = []
        self.search_tracks: List[Track] = []
        self.playlist_tracks: List[Track] = []
        self._active_playlist_name: str = ""
        self._seeking = False
        self._muted_prev_volume: int = max(20, self.config.settings.volume)
        self._stream_meta_by_id: Dict[str, Dict[str, Any]] = {}
        self._active_video_id: str = ""
        self._cache_fallback_tried_for: str = ""
        self._play_generation: int = 0
        self._last_is_playing_icon: Optional[bool] = None
        self._pre_queue_page_idx: int = 0
        self._precache_lock = threading.Lock()
        self._precache_in_flight: set[str] = set()
        self._precache_worker_running: bool = False
        self._precache_pending_tracks: List[Track] = []
        self._radio_generation: int = 0
        self._radio_fetching: bool = False
        self._suggest_seq: int = 0
        self._suppress_suggest: bool = False
        self._artwork_cache: Dict[str, bytes] = {}
        self._artwork_in_flight: set[str] = set()
        self._cards_by_art_url: Dict[str, List[Any]] = {}
        self._ytm_home_cache: Dict[str, List[Track]] = {"listen_again": [], "recently_played": []}
        self._artist_req_seq: int = 0
        self._artist_top_songs: List[Track] = []
        self._artist_collections: List[Playlist] = []
        self._artist_collection_tracks: List[Track] = []
        self._artist_active_collection_name: str = ""
        self._artist_name_current: str = ""
        self._artist_avatar_url: str = ""
        self._pre_artist_page_idx: int = 0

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

        self._vol_save_timer = QTimer(self)
        self._vol_save_timer.setSingleShot(True)
        self._vol_save_timer.setInterval(400)
        self._vol_save_timer.timeout.connect(self._persist_volume)

        self._build_ui()
        self._apply_theme()

        self.search_tracks_loaded.connect(self._render_search_tracks)
        self.playlist_tracks_loaded.connect(self._render_playlist_tracks)
        self.playlists_loaded.connect(self._render_playlists)
        self.artwork_loaded.connect(self._apply_artwork)
        self.card_artwork_loaded.connect(self._apply_card_artwork)
        self.home_data_loaded.connect(self._on_home_data_loaded)
        self.suggestions_loaded.connect(self._on_suggestions_loaded)
        self.artist_page_loaded.connect(self._on_artist_page_loaded)
        self.artist_collection_loaded.connect(self._on_artist_collection_loaded)
        self.remote_command_signal.connect(self._execute_remote_command)
        self.tunnel_url_signal.connect(self._on_tunnel_ready)
        self.status_toast_signal.connect(self._set_status)
        self.playback_error_signal.connect(self._handle_playback_error)
        self.track_ended_signal.connect(self._on_track_ended_auto)
        self.radio_tracks_loaded.connect(self._on_radio_tracks_loaded)

        self._suggest_timer = QTimer(self)
        self._suggest_timer.setSingleShot(True)
        self._suggest_timer.setInterval(240)
        self._suggest_timer.timeout.connect(self._fetch_search_suggestions)

        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick_ui)
        self._timer.start()

        self._refresh_all_libraries()
        self._refresh_home()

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
        self._nav_icon_factories = [
            icon_home,
            icon_music_note,
            icon_disc,
            icon_queue,
            icon_broadcast,
            icon_sliders,
        ]
        nav_items = [
            ("  Home", 0),
            ("  My Playlists", 1),
            ("  Local Lossless (FLAC)", 2),
            ("  Up Next && Queue", 3),
            ("  Online Jam / Mirror", 4),
            ("  Audio && DAC Settings", 5),
        ]
        for label, idx in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("NavBtn")
            btn.setIconSize(QSize(17, 17))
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
        self.stack.addWidget(self._build_home_page())
        self.stack.addWidget(self._build_playlists_page())
        self.stack.addWidget(self._build_local_page())
        self.stack.addWidget(self._build_queue_page())
        self.stack.addWidget(self._build_online_jam_page())
        self.stack.addWidget(self._build_audio_settings_page())
        self.stack.addWidget(self._build_artist_page())

        body.addWidget(nav)
        body.addWidget(self.stack, 1)
        root_layout.addLayout(body, 1)

        # -------------------------------------------------------------- Player Bar
        player_bar = QFrame()
        player_bar.setObjectName("PlayerBar")
        player_bar.setFixedHeight(108)
        pb_layout = QHBoxLayout(player_bar)
        pb_layout.setContentsMargins(20, 12, 20, 12)
        pb_layout.setSpacing(20)

        # Left: Artwork + Track Metadata
        left_wrap = QWidget()
        left_wrap.setAttribute(Qt.WA_TranslucentBackground)
        left_wrap.setMinimumWidth(260)
        left_wrap.setMaximumWidth(360)
        left_row = QHBoxLayout(left_wrap)
        left_row.setContentsMargins(0, 0, 0, 0)
        left_row.setSpacing(14)

        self.art_label = QLabel("♪")
        self.art_label.setObjectName("ArtBox")
        self.art_label.setFixedSize(64, 64)
        self.art_label.setAlignment(Qt.AlignCenter)

        meta_col = QVBoxLayout()
        meta_col.setContentsMargins(0, 2, 0, 2)
        meta_col.setSpacing(4)
        self.now_title = QLabel("Nothing playing")
        self.now_title.setObjectName("Subheading")
        self.now_title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.now_artist = QLabel("Search YouTube Music or open a playlist")
        self.now_artist.setObjectName("Muted")
        self.now_artist.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.signal_badge = QLabel("WASAPI Exclusive Ready")
        self.signal_badge.setObjectName("SignalBadge")
        meta_col.addWidget(self.now_title)
        meta_col.addWidget(self.now_artist)
        meta_col.addWidget(self.signal_badge, 0, Qt.AlignLeft)

        left_row.addWidget(self.art_label)
        left_row.addLayout(meta_col, 1)

        # Center: Transport Controls + Seek Bar
        center_col = QVBoxLayout()
        center_col.setContentsMargins(0, 0, 0, 0)
        center_col.setSpacing(8)
        controls_row = QHBoxLayout()
        controls_row.setAlignment(Qt.AlignCenter)
        controls_row.setSpacing(12)

        self.shuffle_btn = QPushButton()
        self.shuffle_btn.setObjectName("IconToggleBtn")
        self.shuffle_btn.setIconSize(QSize(17, 17))
        self.shuffle_btn.setToolTip("Shuffle: Off")
        self.shuffle_btn.setCursor(Qt.PointingHandCursor)
        self.shuffle_btn.clicked.connect(self.toggle_shuffle)

        self.prev_btn = QPushButton()
        self.prev_btn.setObjectName("TransportBtn")
        self.prev_btn.setIconSize(QSize(16, 16))
        self.prev_btn.setToolTip("Previous Track")
        self.prev_btn.setCursor(Qt.PointingHandCursor)
        self.prev_btn.clicked.connect(self.play_previous)

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayCircleBtn")
        self.play_btn.setIconSize(QSize(22, 22))
        self.play_btn.setToolTip("Play / Pause")
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.clicked.connect(self.toggle_play)

        self.next_btn = QPushButton()
        self.next_btn.setObjectName("TransportBtn")
        self.next_btn.setIconSize(QSize(16, 16))
        self.next_btn.setToolTip("Next Track")
        self.next_btn.setCursor(Qt.PointingHandCursor)
        self.next_btn.clicked.connect(self.play_next)

        self.repeat_btn = QPushButton()
        self.repeat_btn.setObjectName("IconToggleBtn")
        self.repeat_btn.setIconSize(QSize(17, 17))
        self.repeat_btn.setToolTip("Repeat: Off")
        self.repeat_btn.setCursor(Qt.PointingHandCursor)
        self.repeat_btn.clicked.connect(self.cycle_repeat)

        controls_row.addWidget(self.shuffle_btn)
        controls_row.addWidget(self.prev_btn)
        controls_row.addWidget(self.play_btn)
        controls_row.addWidget(self.next_btn)
        controls_row.addWidget(self.repeat_btn)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.pos_label = QLabel("0:00")
        self.pos_label.setObjectName("Muted")
        self.pos_label.setFixedWidth(36)
        self.pos_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.seek_slider = QSlider(Qt.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_release)
        self.dur_label = QLabel("0:00")
        self.dur_label.setObjectName("Muted")
        self.dur_label.setFixedWidth(36)
        self.dur_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        seek_row.addWidget(self.pos_label)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.dur_label)

        center_col.addLayout(controls_row)
        center_col.addLayout(seek_row)

        # Right: Queue Pill + Volume + Status
        right_wrap = QWidget()
        right_wrap.setAttribute(Qt.WA_TranslucentBackground)
        right_wrap.setMinimumWidth(240)
        right_wrap.setMaximumWidth(300)
        right_col = QVBoxLayout(right_wrap)
        right_col.setContentsMargins(0, 2, 0, 2)
        right_col.setSpacing(8)

        vol_row = QHBoxLayout()
        vol_row.setAlignment(Qt.AlignRight)
        vol_row.setSpacing(8)

        self.queue_btn = QPushButton(" Up Next")
        self.queue_btn.setObjectName("QueuePillBtn")
        self.queue_btn.setIconSize(QSize(15, 15))
        self.queue_btn.setToolTip("Open Up Next & Queue")
        self.queue_btn.setCursor(Qt.PointingHandCursor)
        self.queue_btn.clicked.connect(self._toggle_queue_page)

        self.vol_btn = QPushButton()
        self.vol_btn.setObjectName("IconToggleBtn")
        self.vol_btn.setIconSize(QSize(17, 17))
        self.vol_btn.setToolTip("Mute / Unmute")
        self.vol_btn.setCursor(Qt.PointingHandCursor)
        self.vol_btn.clicked.connect(self._toggle_mute)

        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        init_vol = 100 if (
            self.config.settings.wasapi_exclusive and self.config.settings.bit_perfect_volume_lock
        ) else self.config.settings.volume
        self.vol_slider.setValue(init_vol)
        self.vol_slider.setFixedWidth(105)
        self.vol_slider.valueChanged.connect(self._on_volume_change)

        vol_row.addWidget(self.queue_btn)
        vol_row.addWidget(self.vol_btn)
        vol_row.addWidget(self.vol_slider)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("Muted")
        self.status_label.setAlignment(Qt.AlignRight)
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        right_col.addLayout(vol_row)
        right_col.addWidget(self.status_label)

        pb_layout.addWidget(left_wrap, 2)
        pb_layout.addLayout(center_col, 3)
        pb_layout.addWidget(right_wrap, 2)

        root_layout.addWidget(player_bar)
        self.setCentralWidget(root)
        self._switch_page(0)
        self._update_account_buttons()

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(32, 22, 32, 14)
        outer.setSpacing(14)

        # Persistent Top Search Bar (with live autocomplete)
        search_bar = QHBoxLayout()
        search_bar.setSpacing(12)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search songs, artists, or albums on YouTube Music...")
        self.search_input.returnPressed.connect(self._do_search)
        self.search_input.textChanged.connect(self._on_search_text_changed)

        self._suggest_model = QStringListModel(self)
        self._completer = QCompleter(self._suggest_model, self)
        self._completer.setCaseSensitivity(Qt.CaseInsensitive)
        self._completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self._completer.setMaxVisibleItems(8)
        popup = QListView()
        popup.setObjectName("SuggestPopup")
        popup.setUniformItemSizes(True)
        self._completer.setPopup(popup)
        self._completer.activated.connect(self._on_suggestion_selected)
        self.search_input.setCompleter(self._completer)

        search_btn = QPushButton("Search")
        search_btn.setObjectName("PrimaryBtn")
        search_btn.setCursor(Qt.PointingHandCursor)
        search_btn.clicked.connect(self._do_search)
        search_bar.addWidget(self.search_input, 1)
        search_bar.addWidget(search_btn)
        outer.addLayout(search_bar)

        # Inner stack: 0 = Home Grids (Listen Again & Recently Played), 1 = Search Results
        self.home_inner_stack = QStackedWidget()

        # --- Subpage 0: Home Grids ---
        scroll = QScrollArea()
        scroll.setObjectName("HomeScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 8, 8, 16)
        lay.setSpacing(16)

        hour = time.localtime().tm_hour
        greeting = (
            "Good morning" if hour < 12 else ("Good afternoon" if hour < 18 else "Good evening")
        )

        header_row = QHBoxLayout()
        header_col = QVBoxLayout()
        header_col.setSpacing(4)
        h = QLabel(greeting)
        h.setObjectName("Heading")
        sub = QLabel("Click any track to play, or click an artist name to open their Artist Page")
        sub.setObjectName("Muted")
        header_col.addWidget(h)
        header_col.addWidget(sub)

        refresh_home_btn = QPushButton("Refresh Home")
        refresh_home_btn.setCursor(Qt.PointingHandCursor)
        refresh_home_btn.clicked.connect(self._refresh_home)

        header_row.addLayout(header_col, 1)
        header_row.addWidget(refresh_home_btn, 0, Qt.AlignVCenter)
        lay.addLayout(header_row)

        la_title = QLabel("Listen again")
        la_title.setObjectName("HomeSectionTitle")
        lay.addWidget(la_title)

        self.home_listen_again_grid = QGridLayout()
        self.home_listen_again_grid.setSpacing(14)
        self.home_listen_again_grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        lay.addLayout(self.home_listen_again_grid)

        rp_title = QLabel("Recently played")
        rp_title.setObjectName("HomeSectionTitle")
        lay.addWidget(rp_title)

        self.home_recent_grid = QGridLayout()
        self.home_recent_grid.setSpacing(14)
        self.home_recent_grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        lay.addLayout(self.home_recent_grid)

        lay.addStretch(1)
        scroll.setWidget(content)
        self.home_inner_stack.addWidget(scroll)

        # --- Subpage 1: Search Results ---
        results_wrap = QWidget()
        r_lay = QVBoxLayout(results_wrap)
        r_lay.setContentsMargins(0, 6, 0, 0)
        r_lay.setSpacing(12)

        res_top = QHBoxLayout()
        res_top.setSpacing(12)
        back_home_btn = QPushButton("← Back to Home")
        back_home_btn.setCursor(Qt.PointingHandCursor)
        back_home_btn.clicked.connect(self._show_home_grids)
        self.search_results_heading = QLabel("Search Results")
        self.search_results_heading.setObjectName("HomeSectionTitle")
        res_top.addWidget(back_home_btn)
        res_top.addWidget(self.search_results_heading, 1)
        r_lay.addLayout(res_top)

        self.track_list = QListWidget()
        self.track_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.track_list.customContextMenuRequested.connect(self._on_search_context_menu)
        self.track_list.itemDoubleClicked.connect(self._on_track_double_click)
        r_lay.addWidget(self.track_list, 1)
        self.home_inner_stack.addWidget(results_wrap)

        outer.addWidget(self.home_inner_stack, 1)
        return page

    def _build_artist_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(32, 22, 32, 16)
        outer.setSpacing(16)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(12)
        self.artist_back_btn = QPushButton("← Back")
        self.artist_back_btn.setCursor(Qt.PointingHandCursor)
        self.artist_back_btn.clicked.connect(self._on_artist_back)
        top_bar.addWidget(self.artist_back_btn)
        top_bar.addStretch(1)
        outer.addLayout(top_bar)

        # Artist Header Card
        banner = QFrame()
        banner.setObjectName("Card")
        b_lay = QHBoxLayout(banner)
        b_lay.setContentsMargins(22, 18, 22, 18)
        b_lay.setSpacing(20)

        self.artist_avatar = QLabel("♪")
        self.artist_avatar.setObjectName("ArtistAvatar")
        self.artist_avatar.setFixedSize(112, 112)
        self.artist_avatar.setAlignment(Qt.AlignCenter)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)
        self.artist_title_lbl = QLabel("Artist")
        self.artist_title_lbl.setObjectName("Heading")
        self.artist_sub_lbl = QLabel("Loading artist profile...")
        self.artist_sub_lbl.setObjectName("Muted")
        self.artist_sub_lbl.setWordWrap(True)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.artist_play_top_btn = QPushButton("Play Top Songs")
        self.artist_play_top_btn.setObjectName("PrimaryBtn")
        self.artist_play_top_btn.setCursor(Qt.PointingHandCursor)
        self.artist_play_top_btn.clicked.connect(self._play_artist_top_songs)

        self.artist_shuffle_btn = QPushButton("  Shuffle Artist")
        self.artist_shuffle_btn.setIconSize(QSize(15, 15))
        self.artist_shuffle_btn.setCursor(Qt.PointingHandCursor)
        self.artist_shuffle_btn.clicked.connect(self._shuffle_artist_top_songs)

        btn_row.addWidget(self.artist_play_top_btn)
        btn_row.addWidget(self.artist_shuffle_btn)
        btn_row.addStretch(1)

        info_col.addWidget(self.artist_title_lbl)
        info_col.addWidget(self.artist_sub_lbl)
        info_col.addLayout(btn_row)

        b_lay.addWidget(self.artist_avatar, 0, Qt.AlignVCenter)
        b_lay.addLayout(info_col, 1)
        outer.addWidget(banner)

        # Inner stack: 0 = Overview (Top Songs + Albums/Singles/Playlists), 1 = Opened Collection Tracks
        self.artist_inner_stack = QStackedWidget()

        # --- Subpage 0: Artist Overview ---
        scroll = QScrollArea()
        scroll.setObjectName("HomeScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        ov = QWidget()
        ov_lay = QVBoxLayout(ov)
        ov_lay.setContentsMargins(0, 4, 8, 16)
        ov_lay.setSpacing(14)

        top_songs_lbl = QLabel("Top songs")
        top_songs_lbl.setObjectName("HomeSectionTitle")
        ov_lay.addWidget(top_songs_lbl)

        self.artist_top_songs_list = QListWidget()
        self.artist_top_songs_list.setMinimumHeight(260)
        self.artist_top_songs_list.setMaximumHeight(340)
        self.artist_top_songs_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.artist_top_songs_list.customContextMenuRequested.connect(self._on_artist_songs_context_menu)
        self.artist_top_songs_list.itemDoubleClicked.connect(self._on_artist_top_song_double_click)
        ov_lay.addWidget(self.artist_top_songs_list)

        self.artist_collections_lbl = QLabel("Albums, Singles & Playlists")
        self.artist_collections_lbl.setObjectName("HomeSectionTitle")
        ov_lay.addWidget(self.artist_collections_lbl)

        self.artist_collections_grid = QGridLayout()
        self.artist_collections_grid.setSpacing(14)
        self.artist_collections_grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        ov_lay.addLayout(self.artist_collections_grid)

        ov_lay.addStretch(1)
        scroll.setWidget(ov)
        self.artist_inner_stack.addWidget(scroll)

        # --- Subpage 1: Opened Album / Playlist ---
        col_wrap = QWidget()
        c_lay = QVBoxLayout(col_wrap)
        c_lay.setContentsMargins(0, 4, 0, 0)
        c_lay.setSpacing(12)

        col_top = QHBoxLayout()
        col_top.setSpacing(10)
        self.col_title_lbl = QLabel("Album / Playlist")
        self.col_title_lbl.setObjectName("HomeSectionTitle")
        col_play_btn = QPushButton("Play All")
        col_play_btn.setObjectName("PrimaryBtn")
        col_play_btn.setCursor(Qt.PointingHandCursor)
        col_play_btn.clicked.connect(self._play_artist_collection)
        col_shuf_btn = QPushButton("Shuffle")
        col_shuf_btn.setCursor(Qt.PointingHandCursor)
        col_shuf_btn.clicked.connect(self._shuffle_artist_collection)
        col_top.addWidget(self.col_title_lbl, 1)
        col_top.addWidget(col_shuf_btn)
        col_top.addWidget(col_play_btn)
        c_lay.addLayout(col_top)

        self.artist_collection_tracks_list = QListWidget()
        self.artist_collection_tracks_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.artist_collection_tracks_list.customContextMenuRequested.connect(
            self._on_artist_collection_context_menu
        )
        self.artist_collection_tracks_list.itemDoubleClicked.connect(
            self._on_artist_collection_track_double_click
        )
        c_lay.addWidget(self.artist_collection_tracks_list, 1)
        self.artist_inner_stack.addWidget(col_wrap)

        outer.addWidget(self.artist_inner_stack, 1)
        return page

    def _build_playlists_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(16)

        top = QHBoxLayout()
        top.setSpacing(10)
        h = QLabel("My Playlists")
        h.setObjectName("Heading")

        self.shuffle_play_btn = QPushButton("  Shuffle Play")
        self.shuffle_play_btn.setIconSize(QSize(16, 16))
        self.shuffle_play_btn.setCursor(Qt.PointingHandCursor)
        self.shuffle_play_btn.setToolTip("Shuffle and play the selected playlist")
        self.shuffle_play_btn.clicked.connect(self._shuffle_play_current_playlist)

        refresh_btn = QPushButton("Sync Playlists")
        refresh_btn.setObjectName("PrimaryBtn")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self._refresh_all_libraries)

        top.addWidget(h, 1)
        top.addWidget(self.shuffle_play_btn)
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
        self.playlist_tracks_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.playlist_tracks_list.customContextMenuRequested.connect(self._on_playlist_context_menu)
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
        top.setSpacing(10)
        h = QLabel("Local Lossless Library")
        h.setObjectName("Heading")

        self.local_shuffle_btn = QPushButton("  Shuffle All")
        self.local_shuffle_btn.setIconSize(QSize(16, 16))
        self.local_shuffle_btn.setCursor(Qt.PointingHandCursor)
        self.local_shuffle_btn.clicked.connect(self._shuffle_play_local)

        add_btn = QPushButton("Add Music Folder")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_local_folder)
        top.addWidget(h, 1)
        top.addWidget(self.local_shuffle_btn)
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
        self.local_tracks_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.local_tracks_list.customContextMenuRequested.connect(self._on_local_context_menu)
        self.local_tracks_list.itemDoubleClicked.connect(self._on_local_track_double_click)
        lay.addWidget(self.local_tracks_list, 1)
        return page

    def _build_queue_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 28, 32, 20)
        lay.setSpacing(14)

        top = QHBoxLayout()
        h = QLabel("Up Next & Playback Queue")
        h.setObjectName("Heading")
        self.clear_up_next_btn = QPushButton("Clear Play Next")
        self.clear_up_next_btn.setCursor(Qt.PointingHandCursor)
        self.clear_up_next_btn.clicked.connect(self._clear_up_next)
        top.addWidget(h, 1)
        top.addWidget(self.clear_up_next_btn)
        lay.addLayout(top)

        self.queue_now_label = QLabel("Now Playing: Nothing playing yet")
        self.queue_now_label.setObjectName("Muted")
        lay.addWidget(self.queue_now_label)

        up_next_lbl = QLabel("PLAY NEXT  (OUTSIDE PLAYLIST)")
        up_next_lbl.setObjectName("SectionLabel")
        lay.addWidget(up_next_lbl)

        self.up_next_list = QListWidget()
        self.up_next_list.setMaximumHeight(210)
        self.up_next_list.itemDoubleClicked.connect(self._on_up_next_double_click)
        lay.addWidget(self.up_next_list)

        self.playlist_queue_lbl = QLabel("NEXT IN PLAYLIST")
        self.playlist_queue_lbl.setObjectName("SectionLabel")
        lay.addWidget(self.playlist_queue_lbl)

        self.playlist_queue_list = QListWidget()
        self.playlist_queue_list.itemDoubleClicked.connect(self._on_playlist_queue_double_click)
        lay.addWidget(self.playlist_queue_list, 1)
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

    # ------------------------------------------------------------------ Icons & Theme
    def _icon_palette(self) -> Dict[str, str]:
        if self.config.settings.theme_mode == "light":
            return {
                "fg": "#16192C",
                "muted": "#5A627A",
                "active": "#3358D4",
            }
        return {
            "fg": "#EEF1FF",
            "muted": "#9AA3C2",
            "active": "#A7C0FF",
        }

    def _refresh_all_icons(self) -> None:
        pal = self._icon_palette()
        cur_idx = self.stack.currentIndex()
        for i, btn in enumerate(self.nav_buttons):
            color = pal["active"] if i == cur_idx else pal["muted"]
            btn.setIcon(self._nav_icon_factories[i](17, color))

        self.prev_btn.setIcon(icon_prev(16, pal["fg"]))
        self.next_btn.setIcon(icon_next(16, pal["fg"]))
        self._update_play_icon(self.engine.is_playing, force=True)
        self._update_shuffle_repeat_ui()
        self._update_volume_icon()
        self._update_queue_button()
        self.shuffle_play_btn.setIcon(icon_shuffle(15, pal["fg"]))
        self.local_shuffle_btn.setIcon(icon_shuffle(15, pal["fg"]))
        self.artist_shuffle_btn.setIcon(icon_shuffle(15, pal["fg"]))

    def _update_play_icon(self, playing: bool, force: bool = False) -> None:
        if not force and self._last_is_playing_icon is playing:
            return
        self._last_is_playing_icon = playing
        self.play_btn.setIcon(icon_pause(22, "#FFFFFF") if playing else icon_play(22, "#FFFFFF"))
        self.play_btn.setToolTip("Pause" if playing else "Play")

    def _update_shuffle_repeat_ui(self) -> None:
        pal = self._icon_palette()
        shuf_on = self.qm.shuffle_enabled
        self.shuffle_btn.setProperty("active", shuf_on)
        self.shuffle_btn.style().unpolish(self.shuffle_btn)
        self.shuffle_btn.style().polish(self.shuffle_btn)
        self.shuffle_btn.setIcon(icon_shuffle(17, pal["active"] if shuf_on else pal["muted"]))
        self.shuffle_btn.setToolTip("Shuffle: On" if shuf_on else "Shuffle: Off")

        rep = self.qm.repeat_mode
        rep_on = rep != "off"
        self.repeat_btn.setProperty("active", rep_on)
        self.repeat_btn.style().unpolish(self.repeat_btn)
        self.repeat_btn.style().polish(self.repeat_btn)
        self.repeat_btn.setIcon(
            icon_repeat(17, pal["active"] if rep_on else pal["muted"], repeat_one=(rep == "one"))
        )
        rep_labels = {"off": "Repeat: Off", "all": "Repeat: Playlist", "one": "Repeat: Track"}
        self.repeat_btn.setToolTip(rep_labels.get(rep, "Repeat: Off"))

    def _update_volume_icon(self) -> None:
        pal = self._icon_palette()
        val = self.vol_slider.value()
        self.vol_btn.setIcon(icon_volume(val, 17, pal["fg"] if val > 0 else pal["muted"]))

    def _update_queue_button(self) -> None:
        pal = self._icon_palette()
        count = len(self.qm.up_next)
        on_queue_page = self.stack.currentIndex() == 3
        active = on_queue_page or count > 0
        self.queue_btn.setProperty("active", active)
        self.queue_btn.style().unpolish(self.queue_btn)
        self.queue_btn.style().polish(self.queue_btn)
        self.queue_btn.setIcon(icon_queue(15, pal["active"] if active else pal["muted"]))
        self.queue_btn.setText(f" Up Next ({count})" if count > 0 else " Up Next")

    # ------------------------------------------------------------------ Actions
    def _switch_page(self, idx: int) -> None:
        if idx not in (3, 6):
            self._pre_queue_page_idx = idx
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == idx)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if idx == 0 and self.home_inner_stack.currentIndex() != 0:
            self._show_home_grids()
        if idx == 3:
            self._refresh_queue_view()
        self._refresh_all_icons()

    def _toggle_queue_page(self) -> None:
        if self.stack.currentIndex() == 3:
            self._switch_page(self._pre_queue_page_idx)
        else:
            self._switch_page(3)

    def _apply_theme(self) -> None:
        is_dark = self.config.settings.theme_mode != "light"
        qss = build_material3_qss(
            mode="dark" if is_dark else "light",
            accent=self.config.settings.accent_color,
        )
        self.setStyleSheet(qss)
        self.theme_btn.setText("Switch to Light Mode" if is_dark else "Switch to Gemini Dark")
        apply_windows_titlebar_theme(self, is_dark=is_dark)
        self._refresh_all_icons()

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
        self._refresh_home()

    def _on_ytm_raw_headers(self, raw_headers: str) -> None:
        ok, msg = self.ytm.save_raw_browser_headers(raw_headers)
        self._update_account_buttons()
        self._set_status(msg)
        if not ok:
            QMessageBox.warning(self, "YouTube Music Headers", msg)
            return
        self._refresh_all_libraries()
        self._refresh_home()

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

    def _populate_track_list(
        self,
        list_widget: QListWidget,
        tracks: List[Track],
        subtitle_fn: Callable[[Track], str],
    ) -> None:
        pal = self._icon_palette()
        list_widget.clear()
        for t in tracks:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 62))
            dur = _fmt_time(t.duration_sec) if t.duration_sec else ""
            row = TrackRowWidget(
                title=t.title,
                subtitle=subtitle_fn(t),
                duration_text=dur,
                action_label="Play Next",
                on_action=lambda tr=t: self.queue_play_next(tr),
                action_icon_color=pal["active"],
            )
            list_widget.addItem(item)
            list_widget.setItemWidget(item, row)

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

        def _local_sub(t: Track) -> str:
            fmt = (
                f"{t.codec} {t.sample_rate_hz / 1000:.1f}kHz/{t.bit_depth}bit"
                if t.sample_rate_hz
                else t.codec
            )
            return f"{t.display_artist_album}  •  {fmt}" if fmt else t.display_artist_album

        self._populate_track_list(self.local_tracks_list, self.local_lib.tracks, _local_sub)

    def _on_playlist_clicked(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.UserRole)
        pl = next((p for p in self.playlists if p.id == pid), None)
        if not pl:
            return
        self._active_playlist_name = pl.name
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
            self.playlist_tracks_loaded.emit(tracks)

        threading.Thread(target=_load, daemon=True).start()

    def _on_search_text_changed(self, text: str) -> None:
        if self._suppress_suggest:
            return
        q = text.strip()
        if not q:
            self._suggest_timer.stop()
            self._suggest_model.setStringList([])
            self._show_home_grids()
            return
        if len(q) < 2:
            self._suggest_timer.stop()
            self._suggest_model.setStringList([])
            return
        self._suggest_timer.start()

    def _show_home_grids(self) -> None:
        self.home_inner_stack.setCurrentIndex(0)

    def _fetch_search_suggestions(self) -> None:
        q = self.search_input.text().strip()
        if len(q) < 2:
            return
        self._suggest_seq += 1
        seq = self._suggest_seq

        def _worker():
            items = self.ytm.get_search_suggestions(q, limit=8)
            self.suggestions_loaded.emit(seq, items)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_suggestions_loaded(self, seq: int, items: List[str]) -> None:
        if seq != self._suggest_seq or not self.search_input.hasFocus():
            return
        self._suggest_model.setStringList(items)
        if items:
            self._completer.complete()

    def _on_suggestion_selected(self, text: str) -> None:
        self._suppress_suggest = True
        self.search_input.setText(text)
        self._suppress_suggest = False
        self._suggest_timer.stop()
        self._do_search()

    def _do_search(self) -> None:
        q = self.search_input.text().strip()
        if not q:
            self._show_home_grids()
            return
        self._suggest_timer.stop()
        if self._completer.popup() and self._completer.popup().isVisible():
            self._completer.popup().hide()
        self.search_results_heading.setText(f"Results for \"{q}\"")
        self.home_inner_stack.setCurrentIndex(1)
        self._set_status(f"Searching YouTube Music for '{q}'...")

        def _worker():
            tracks = self.ytm.search_tracks(q, limit=25)
            self.search_tracks_loaded.emit(tracks)

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------ Home Grid
    def _refresh_home(self) -> None:
        # Immediately render local history so Home is never blank while YTM loads
        self._render_home_grids()

        def _worker():
            data = self.ytm.get_home_recommendations(max_per_section=10)
            self.home_data_loaded.emit(data)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_home_data_loaded(self, data: Dict[str, List[Track]]) -> None:
        self._ytm_home_cache = data or {"listen_again": [], "recently_played": []}
        self._render_home_grids()

    @staticmethod
    def _merge_unique_tracks(primary: List[Track], secondary: List[Track], limit: int = 10) -> List[Track]:
        out: List[Track] = []
        seen: set[str] = set()
        for t in list(primary) + list(secondary):
            if t.id and t.id not in seen:
                seen.add(t.id)
                out.append(t)
                if len(out) >= limit:
                    break
        return out

    def _clear_grid(self, grid: QGridLayout) -> None:
        while grid.count():
            item = grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _populate_card_grid(self, grid: QGridLayout, tracks: List[Track], empty_text: str, cols: int = 5) -> None:
        self._clear_grid(grid)
        if not tracks:
            lbl = QLabel(empty_text)
            lbl.setObjectName("Muted")
            grid.addWidget(lbl, 0, 0)
            return

        for idx, track in enumerate(tracks):
            card = TrackCardWidget(
                track=track,
                on_play=self.play_search_track_with_radio,
                on_open_artist=self.open_artist_page,
                on_play_next=self.queue_play_next,
                on_add_up_next=self.queue_add_to_up_next,
            )
            r, c = divmod(idx, cols)
            grid.addWidget(card, r, c)

            url = track.artwork_url
            if url:
                self._request_card_artwork(url, card)

    def _request_card_artwork(self, url: str, target: Any) -> None:
        cached = self._artwork_cache.get(url)
        if cached:
            target.set_artwork_bytes(cached)
        else:
            self._cards_by_art_url.setdefault(url, []).append(target)
            if url not in self._artwork_in_flight:
                self._artwork_in_flight.add(url)
                threading.Thread(
                    target=self._fetch_card_artwork, args=(url,), daemon=True
                ).start()

    def _render_home_grids(self) -> None:
        self._cards_by_art_url.clear()
        local_most = self.history.get_most_played(limit=10)
        local_recent = self.history.get_recently_played(limit=10)

        listen_again = self._merge_unique_tracks(
            local_most,
            self._ytm_home_cache.get("listen_again", []),
            limit=10,
        )
        recently_played = self._merge_unique_tracks(
            local_recent,
            self._ytm_home_cache.get("recently_played", []),
            limit=10,
        )

        self._populate_card_grid(
            self.home_listen_again_grid,
            listen_again,
            "Play a few songs or sign in to YouTube Music to see your Listen Again picks here.",
            cols=5,
        )
        self._populate_card_grid(
            self.home_recent_grid,
            recently_played,
            "No recently played tracks yet — search for a song or open a playlist to start listening.",
            cols=5,
        )

    def _fetch_card_artwork(self, url: str) -> None:
        try:
            resp = requests.get(url, timeout=8)
            if resp.status_code == 200 and resp.content:
                self.card_artwork_loaded.emit(url, resp.content)
        except Exception:
            pass
        finally:
            self._artwork_in_flight.discard(url)

    def _apply_card_artwork(self, url: str, data: bytes) -> None:
        self._artwork_cache[url] = data
        cards = self._cards_by_art_url.pop(url, [])
        for card in cards:
            try:
                card.set_artwork_bytes(data)
            except RuntimeError:
                pass
        if url == self._artist_avatar_url:
            pix = QPixmap()
            if pix.loadFromData(data):
                self.artist_avatar.setPixmap(_rounded_pixmap(pix, size=112, radius=56))

    # ------------------------------------------------------------------ Artist Page
    def open_artist_page(self, artist_name: str, artist_id: str = "") -> None:
        clean_name = (artist_name or "").strip()
        if not clean_name:
            return
        if self.stack.currentIndex() != 6:
            self._pre_artist_page_idx = self.stack.currentIndex()

        self._artist_req_seq += 1
        seq = self._artist_req_seq
        self._artist_name_current = clean_name
        self._artist_top_songs = []
        self._artist_collections = []
        self._artist_avatar_url = ""

        self.artist_title_lbl.setText(clean_name)
        self.artist_sub_lbl.setText("Loading top songs, albums & playlists...")
        self.artist_avatar.setPixmap(QPixmap())
        self.artist_avatar.setText(clean_name[0].upper())
        self.artist_top_songs_list.clear()
        self._clear_grid(self.artist_collections_grid)
        self.artist_inner_stack.setCurrentIndex(0)
        self.artist_back_btn.setText("← Back")
        self._switch_page(6)
        self._set_status(f"Loading artist page: {clean_name}...")

        def _worker():
            data = self.ytm.get_artist_page(clean_name, artist_id)
            self.artist_page_loaded.emit(seq, data)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_artist_page_loaded(self, seq: int, data: Dict[str, Any]) -> None:
        if seq != self._artist_req_seq:
            return
        name = data.get("name") or self._artist_name_current
        self._artist_name_current = name
        self.artist_title_lbl.setText(name)

        subs = data.get("subscribers") or ""
        desc = data.get("description") or ""
        if len(desc) > 220:
            desc = desc[:217].rstrip() + "…"
        summary = "  •  ".join(p for p in (subs, desc) if p) or "YouTube Music Artist"
        self.artist_sub_lbl.setText(summary)

        art_url = data.get("artwork_url") or ""
        self._artist_avatar_url = art_url
        if art_url:
            cached = self._artwork_cache.get(art_url)
            if cached:
                pix = QPixmap()
                if pix.loadFromData(cached):
                    self.artist_avatar.setPixmap(_rounded_pixmap(pix, size=112, radius=56))
            elif art_url not in self._artwork_in_flight:
                self._artwork_in_flight.add(art_url)
                threading.Thread(
                    target=self._fetch_card_artwork, args=(art_url,), daemon=True
                ).start()

        self._artist_top_songs = list(data.get("top_songs") or [])
        self._populate_track_list(
            self.artist_top_songs_list,
            self._artist_top_songs,
            lambda t: t.display_artist_album,
        )

        self._artist_collections = list(data.get("collections") or [])
        self._clear_grid(self.artist_collections_grid)
        if not self._artist_collections:
            empty = QLabel("No albums or playlists found for this artist.")
            empty.setObjectName("Muted")
            self.artist_collections_grid.addWidget(empty, 0, 0)
        else:
            cols = 5
            for idx, col in enumerate(self._artist_collections):
                card = CollectionCardWidget(col, on_open=self._open_artist_collection)
                r, c = divmod(idx, cols)
                self.artist_collections_grid.addWidget(card, r, c)
                if col.artwork_url:
                    self._request_card_artwork(col.artwork_url, card)

        self._set_status(
            f"{name}: {len(self._artist_top_songs)} top songs, {len(self._artist_collections)} albums & playlists"
        )

    def _open_artist_collection(self, collection: Playlist) -> None:
        seq = self._artist_req_seq
        self._artist_active_collection_name = collection.name
        self._artist_collection_tracks = []
        self.col_title_lbl.setText(f"{collection.name}  ({collection.description})")
        self.artist_collection_tracks_list.clear()
        self.artist_back_btn.setText(f"← Back to {self._artist_name_current}")
        self.artist_inner_stack.setCurrentIndex(1)
        self._set_status(f"Loading {collection.name}...")

        def _worker():
            tracks = self.ytm.get_collection_tracks(collection)
            self.artist_collection_loaded.emit(seq, collection, tracks)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_artist_collection_loaded(self, seq: int, collection: Playlist, tracks: List[Track]) -> None:
        if seq != self._artist_req_seq:
            return
        self._artist_collection_tracks = list(tracks)
        self._populate_track_list(
            self.artist_collection_tracks_list,
            self._artist_collection_tracks,
            lambda t: t.display_artist_album,
        )
        self._set_status(f"{collection.name}: {len(tracks)} tracks")

    def _on_artist_back(self) -> None:
        if self.artist_inner_stack.currentIndex() == 1:
            self.artist_inner_stack.setCurrentIndex(0)
            self.artist_back_btn.setText("← Back")
        else:
            self._switch_page(self._pre_artist_page_idx)

    def _play_artist_top_songs(self) -> None:
        if self._artist_top_songs:
            self._active_playlist_name = f"{self._artist_name_current} — Top Songs"
            self.play_queue(self._artist_top_songs, 0)

    def _shuffle_artist_top_songs(self) -> None:
        if self._artist_top_songs:
            track = self.qm.shuffle_play(self._artist_top_songs)
            self.qm.queue_source_label = f"{self._artist_name_current} — Top Songs"
            self._update_shuffle_repeat_ui()
            if track:
                self._play_track(track)

    def _on_artist_top_song_double_click(self, _item) -> None:
        idx = self.artist_top_songs_list.currentRow()
        if 0 <= idx < len(self._artist_top_songs):
            self._active_playlist_name = f"{self._artist_name_current} — Top Songs"
            self.play_queue(self._artist_top_songs, idx)

    def _play_artist_collection(self) -> None:
        if self._artist_collection_tracks:
            self._active_playlist_name = self._artist_active_collection_name
            self.play_queue(self._artist_collection_tracks, 0)

    def _shuffle_artist_collection(self) -> None:
        if self._artist_collection_tracks:
            track = self.qm.shuffle_play(self._artist_collection_tracks)
            self.qm.queue_source_label = self._artist_active_collection_name or "Album"
            self._update_shuffle_repeat_ui()
            if track:
                self._play_track(track)

    def _on_artist_collection_track_double_click(self, _item) -> None:
        idx = self.artist_collection_tracks_list.currentRow()
        if 0 <= idx < len(self._artist_collection_tracks):
            self._active_playlist_name = self._artist_active_collection_name
            self.play_queue(self._artist_collection_tracks, idx)

    def _on_artist_songs_context_menu(self, pos: QPoint) -> None:
        self._show_track_context_menu(self.artist_top_songs_list, self._artist_top_songs, pos)

    def _on_artist_collection_context_menu(self, pos: QPoint) -> None:
        self._show_track_context_menu(
            self.artist_collection_tracks_list, self._artist_collection_tracks, pos
        )

    def _render_search_tracks(self, tracks: List[Track]) -> None:
        self.search_tracks = list(tracks)
        self._populate_track_list(self.track_list, self.search_tracks, lambda t: t.display_artist_album)
        self._set_status(f"Found {len(tracks)} tracks")

    def _render_playlist_tracks(self, tracks: List[Track]) -> None:
        self.playlist_tracks = list(tracks)
        self._populate_track_list(
            self.playlist_tracks_list, self.playlist_tracks, lambda t: t.display_artist_album
        )
        prefix = f"{self._active_playlist_name}: " if self._active_playlist_name else ""
        self._set_status(f"{prefix}{len(tracks)} tracks")

    def _show_track_context_menu(
        self,
        list_widget: QListWidget,
        tracks: List[Track],
        pos: QPoint,
        start_radio: bool = False,
    ) -> None:
        item = list_widget.itemAt(pos)
        if not item:
            return
        idx = list_widget.row(item)
        if not (0 <= idx < len(tracks)):
            return
        track = tracks[idx]

        menu = QMenu(self)
        act_play = QAction("Play Now (Start Radio Mix)" if start_radio else "Play Now", self)
        act_artist = QAction(f"Go to Artist: {track.artist}", self)
        act_next = QAction("Play Next (Outside Playlist)", self)
        act_append = QAction("Add to End of Up Next", self)

        if start_radio:
            act_play.triggered.connect(lambda: self.play_search_track_with_radio(track))
        else:
            act_play.triggered.connect(lambda: self.play_queue(tracks, idx))
        act_artist.triggered.connect(lambda: self.open_artist_page(track.artist, track.artist_id))
        act_next.triggered.connect(lambda: self.queue_play_next(track))
        act_append.triggered.connect(lambda: self.queue_add_to_up_next(track))

        menu.addAction(act_play)
        menu.addAction(act_artist)
        menu.addSeparator()
        menu.addAction(act_next)
        menu.addAction(act_append)
        menu.exec(list_widget.mapToGlobal(pos))

    def _on_search_context_menu(self, pos: QPoint) -> None:
        self._show_track_context_menu(self.track_list, self.search_tracks, pos, start_radio=True)

    def _on_playlist_context_menu(self, pos: QPoint) -> None:
        self._show_track_context_menu(self.playlist_tracks_list, self.playlist_tracks, pos)

    def _on_local_context_menu(self, pos: QPoint) -> None:
        self._show_track_context_menu(self.local_tracks_list, self.local_lib.tracks, pos)

    def _on_track_double_click(self, _item) -> None:
        idx = self.track_list.currentRow()
        if 0 <= idx < len(self.search_tracks):
            self.play_search_track_with_radio(self.search_tracks[idx])

    def _on_playlist_track_double_click(self, _item) -> None:
        idx = self.playlist_tracks_list.currentRow()
        if 0 <= idx < len(self.playlist_tracks):
            self.play_queue(self.playlist_tracks, idx)

    def _on_local_track_double_click(self, _item) -> None:
        idx = self.local_tracks_list.currentRow()
        if 0 <= idx < len(self.local_lib.tracks):
            self.play_queue(self.local_lib.tracks, idx)

    def _shuffle_play_current_playlist(self) -> None:
        if not self.playlist_tracks:
            self._set_status("Select a playlist first to shuffle-play")
            return
        track = self.qm.shuffle_play(self.playlist_tracks)
        self._update_shuffle_repeat_ui()
        if track:
            self._play_track(track)

    def _shuffle_play_local(self) -> None:
        if not self.local_lib.tracks:
            self._set_status("Add a local music folder first")
            return
        track = self.qm.shuffle_play(self.local_lib.tracks)
        self._update_shuffle_repeat_ui()
        if track:
            self._play_track(track)

    # ------------------------------------------------------------------ Queue Page
    def _refresh_queue_view(self) -> None:
        cur = self.qm.current_track
        if cur:
            src_tag = "Up Next" if self.qm.playing_from_up_next else (
                "Shuffled Playlist" if self.qm.shuffle_enabled else "Playlist"
            )
            self.queue_now_label.setText(f"Now Playing ({src_tag}):  {cur.title} — {cur.artist}")
        else:
            self.queue_now_label.setText("Now Playing: Nothing playing yet")

        self.up_next_list.clear()
        if not self.qm.up_next:
            empty_item = QListWidgetItem("No Play Next tracks queued — click 'Play Next' on any song in Search or Playlists.")
            empty_item.setFlags(Qt.NoItemFlags)
            self.up_next_list.addItem(empty_item)
        else:
            for idx, t in enumerate(self.qm.up_next):
                item = QListWidgetItem()
                item.setSizeHint(QSize(0, 60))
                dur = _fmt_time(t.duration_sec) if t.duration_sec else ""
                row = TrackRowWidget(
                    title=t.title,
                    subtitle=t.display_artist_album,
                    duration_text=dur,
                    on_action=lambda i=idx: self._remove_up_next(i),
                    is_remove=True,
                )
                self.up_next_list.addItem(item)
                self.up_next_list.setItemWidget(item, row)

        upcoming = self.qm.upcoming_playlist_tracks()
        shuf_tag = "  (SHUFFLED)" if self.qm.shuffle_enabled else ""
        src_hdr = self.qm.queue_source_label.upper()
        self.playlist_queue_lbl.setText(f"NEXT IN {src_hdr} ({len(upcoming)}){shuf_tag}")
        self.playlist_queue_list.clear()
        if not upcoming:
            empty_msg = (
                "Building Radio recommendations..."
                if self.qm.is_radio_mode and self._radio_fetching
                else "End of current queue."
            )
            empty_pl = QListWidgetItem(empty_msg)
            empty_pl.setFlags(Qt.NoItemFlags)
            self.playlist_queue_list.addItem(empty_pl)
        else:
            for t in upcoming[:100]:
                dur = _fmt_time(t.duration_sec) if t.duration_sec else ""
                self.playlist_queue_list.addItem(f"{t.title} — {t.artist}   {dur}")

        self._update_queue_button()

    def _remove_up_next(self, idx: int) -> None:
        self.qm.remove_up_next(idx)
        self._refresh_queue_view()
        self._broadcast_soon()

    def _clear_up_next(self) -> None:
        self.qm.clear_up_next()
        self._refresh_queue_view()
        self._set_status("Cleared Play Next queue")
        self._broadcast_soon()

    def _on_up_next_double_click(self, _item) -> None:
        idx = self.up_next_list.currentRow()
        track = self.qm.play_up_next_at(idx)
        if track:
            self._play_track(track)

    def _on_playlist_queue_double_click(self, _item) -> None:
        offset = self.playlist_queue_list.currentRow()
        target_idx = self.qm.current_index + 1 + offset
        track = self.qm.jump_to_playlist_index(target_idx)
        if track:
            self._play_track(track)

    # ------------------------------------------------------------------ Playback
    def play_queue(self, tracks: List[Track], start_index: int = 0) -> None:
        self._radio_generation += 1
        self._radio_fetching = False
        label = self._active_playlist_name or "Playlist"
        track = self.qm.set_playlist(tracks, start_index=start_index, is_radio=False, source_label=label)
        if track:
            self._play_track(track)

    def play_search_track_with_radio(self, track: Track) -> None:
        """Play a searched track and automatically build a YouTube Music Radio queue from it."""
        self._radio_generation += 1
        radio_gen = self._radio_generation
        self.qm.set_playlist(
            [track],
            start_index=0,
            is_radio=True,
            source_label=f"Radio · {track.title}",
        )
        self._play_track(track)
        self._fetch_radio_for_track(track, radio_gen)

    def _fetch_radio_for_track(self, seed_track: Track, radio_gen: int) -> None:
        if seed_track.source != "ytm" or not seed_track.source_uri:
            return
        self._radio_fetching = True
        self._refresh_queue_view()

        def _worker():
            try:
                recs = self.ytm.get_radio_recommendations(seed_track.source_uri, limit=25)
                self.radio_tracks_loaded.emit(radio_gen, recs)
            except Exception:
                self.radio_tracks_loaded.emit(radio_gen, [])

        threading.Thread(target=_worker, daemon=True).start()

    def _on_radio_tracks_loaded(self, radio_gen: int, tracks: List[Track]) -> None:
        if radio_gen != self._radio_generation:
            return
        self._radio_fetching = False
        if not self.qm.is_radio_mode or not tracks:
            self._refresh_queue_view()
            return
        added = self.qm.append_to_playlist_queue(tracks)
        self._refresh_queue_view()
        if added > 0:
            self._schedule_precache_upcoming()
            self._set_status(f"Radio Mix ready: +{added} recommended tracks")
            self._broadcast_soon()

    def queue_play_next(self, track: Track) -> None:
        start_now = self.qm.add_play_next(track)
        if start_now:
            self._play_track(track)
        else:
            self._set_status(f"Playing next: {track.title} ({len(self.qm.up_next)} in Up Next)")
            self._refresh_queue_view()
            self._schedule_precache_upcoming()
            self._broadcast_soon()

    def queue_add_to_up_next(self, track: Track) -> None:
        start_now = self.qm.add_to_up_next(track)
        if start_now:
            self._play_track(track)
        else:
            self._set_status(f"Added to Up Next: {track.title} ({len(self.qm.up_next)} queued)")
            self._refresh_queue_view()
            self._schedule_precache_upcoming()
            self._broadcast_soon()

    def _schedule_precache_upcoming(self, lookahead: int = 2) -> None:
        """Silently pre-download the next upcoming tracks into local cache for instant transitions."""
        candidates: List[Track] = []
        for t in self.qm.up_next:
            if len(candidates) >= lookahead:
                break
            candidates.append(t)
        for t in self.qm.upcoming_playlist_tracks():
            if len(candidates) >= lookahead:
                break
            if all(c.id != t.id for c in candidates):
                candidates.append(t)

        if not candidates:
            return

        with self._precache_lock:
            self._precache_pending_tracks = candidates
            if self._precache_worker_running:
                return
            self._precache_worker_running = True

        def _worker():
            while True:
                with self._precache_lock:
                    if not self._precache_pending_tracks:
                        self._precache_worker_running = False
                        return
                    t = self._precache_pending_tracks.pop(0)

                try:
                    if t.source == "local":
                        continue
                    if self.local_lib.match_local_lossless(t.title, t.artist):
                        continue
                    vid = t.source_uri
                    if t.source == "spotify":
                        match = self.ytm.find_best_match(t.title, t.artist)
                        if not match:
                            continue
                        vid = match.source_uri
                        t.source_uri = vid
                        t.source = "ytm"
                    if not vid or self.ytm.is_cached(vid):
                        continue
                    self.ytm.download_audio_to_cache(vid)
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    def _play_track(self, track: Track) -> None:
        self._play_generation += 1
        gen = self._play_generation

        self.now_title.setText(track.title)
        self.now_artist.setText(track.display_artist_album)
        self._set_status(f"Resolving highest bitrate for {track.title}...")
        self._active_video_id = ""
        self._cache_fallback_tried_for = ""
        self.history.record_play(track)
        self._render_home_grids()
        self._refresh_queue_view()
        self._schedule_precache_upcoming()

        # Endless Radio: auto-extend recommendations when approaching the end of a Radio Mix
        if (
            self.qm.is_radio_mode
            and not self.qm.playing_from_up_next
            and not self._radio_fetching
            and len(self.qm.upcoming_playlist_tracks()) <= 2
            and len(self.qm.original_queue) > 1
        ):
            self._fetch_radio_for_track(track, self._radio_generation)

        if track.artwork_url:
            threading.Thread(target=self._fetch_artwork, args=(track.artwork_url,), daemon=True).start()
        else:
            self.art_label.setPixmap(QPixmap())
            self.art_label.setText("♪")

        def _resolve_and_play():
            try:
                if gen != self._play_generation:
                    return
                if track.source == "local":
                    self._stream_meta_by_id[track.id] = {"type": "local", "path": track.source_uri}
                    self.engine.play(track.source_uri)
                    self.status_toast_signal.emit(f"Playing lossless: {track.title}")
                    self._broadcast_soon()
                    return

                local_hit = self.local_lib.match_local_lossless(track.title, track.artist)
                if gen != self._play_generation:
                    return
                if local_hit:
                    self._stream_meta_by_id[track.id] = {"type": "local", "path": local_hit.source_uri}
                    self.engine.play(local_hit.source_uri)
                    self.status_toast_signal.emit(f"Matched local lossless: {local_hit.codec}")
                    self._broadcast_soon()
                    return

                video_id = track.source_uri
                if track.source == "spotify":
                    match = self.ytm.find_best_match(track.title, track.artist)
                    if gen != self._play_generation:
                        return
                    if not match:
                        self.status_toast_signal.emit(f"No stream match found for {track.title}")
                        return
                    video_id = match.source_uri

                self._active_video_id = video_id
                stream_url, meta = self.ytm.resolve_highest_bitrate_stream(video_id)
                if gen != self._play_generation:
                    return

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
                if gen == self._play_generation:
                    self.status_toast_signal.emit(f"Playback error: {exc}")

        threading.Thread(target=_resolve_and_play, daemon=True).start()

    def _handle_playback_error(self, err_msg: str) -> None:
        """If direct remote HTTPS playback fails (e.g. YouTube 403), cache via yt-dlp and play locally."""
        vid = self._active_video_id
        gen = self._play_generation
        if vid and self._cache_fallback_tried_for != vid:
            self._cache_fallback_tried_for = vid
            self.ytm.direct_stream_blocked = True
            self._set_status("Buffering track locally via yt-dlp...")

            def _cache_and_play():
                try:
                    local_path = self.ytm.download_audio_to_cache(vid)
                    if gen != self._play_generation:
                        return
                    if self.qm.current_track is not None:
                        t = self.qm.current_track
                        self._stream_meta_by_id[t.id] = {"type": "local", "path": str(local_path)}
                    self.engine.play(str(local_path))
                    self.status_toast_signal.emit("Playing buffered audio via WASAPI")
                    self._broadcast_soon()
                except Exception as exc:
                    if gen == self._play_generation:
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
        if self.qm.current_track is None and self.playlist_tracks:
            self.play_queue(self.playlist_tracks, 0)
            return
        playing = self.engine.toggle_play_pause()
        self._update_play_icon(playing)
        self._broadcast_soon()

    def toggle_shuffle(self) -> None:
        enabled = self.qm.toggle_shuffle()
        self._update_shuffle_repeat_ui()
        self._refresh_queue_view()
        self._schedule_precache_upcoming()
        self._set_status("Playlist Shuffle: On" if enabled else "Playlist Shuffle: Off")
        self._broadcast_soon()

    def cycle_repeat(self) -> None:
        mode = self.qm.cycle_repeat()
        self._update_shuffle_repeat_ui()
        labels = {"off": "Repeat: Off", "all": "Repeat: Playlist", "one": "Repeat: Current Track"}
        self._set_status(labels.get(mode, "Repeat: Off"))
        self._broadcast_soon()

    def play_next(self) -> None:
        nxt = self.qm.next_track(auto=False)
        if nxt:
            self._play_track(nxt)
        else:
            self._set_status("End of playlist")

    def _on_track_ended_auto(self) -> None:
        nxt = self.qm.next_track(auto=True)
        if nxt:
            self._play_track(nxt)
        else:
            self._update_play_icon(False)
            self._set_status("Finished playlist")
            self._broadcast_soon()

    def play_previous(self) -> None:
        if self.engine.position_sec > 3.0:
            self.engine.seek(0)
            return
        prev = self.qm.previous_track()
        if prev:
            self._play_track(prev)

    def _on_engine_track_end(self) -> None:
        # Thread-safe signal emission from libmpv's background event thread to Qt's main GUI thread
        self.track_ended_signal.emit()

    def _on_seek_release(self) -> None:
        self._seeking = False
        dur = self.engine.duration_sec
        if dur > 0:
            target = (self.seek_slider.value() / 1000.0) * dur
            self.engine.seek(target)
            self._broadcast_soon()

    def _toggle_mute(self) -> None:
        cur = self.vol_slider.value()
        if cur > 0:
            self._muted_prev_volume = cur
            self.vol_slider.setValue(0)
        else:
            self.vol_slider.setValue(self._muted_prev_volume or 35)

    def _on_volume_change(self, val: int) -> None:
        # If the user explicitly drags the volume slider or mutes while Bit-Perfect Volume Lock
        # is active, automatically unlock it so in-app volume control always responds immediately.
        if self.config.settings.bit_perfect_volume_lock and val != 100:
            self.config.settings.bit_perfect_volume_lock = False
            self.engine.bit_perfect_volume_lock = False
            self.vol_lock_chk.blockSignals(True)
            self.vol_lock_chk.setChecked(False)
            self.vol_lock_chk.blockSignals(False)
            self.config.save()
            self._set_status("In-app volume active (Bit-Perfect Volume Lock off)")
        self.engine.set_volume(val)
        self._update_volume_icon()
        if not (self.config.settings.wasapi_exclusive and self.config.settings.bit_perfect_volume_lock):
            self._vol_save_timer.start()
        self._broadcast_soon()

    def _persist_volume(self) -> None:
        self.config.settings.volume = self.vol_slider.value()
        self.config.save()

    def _tick_ui(self) -> None:
        pos = self.engine.position_sec
        dur = self.engine.duration_sec
        self.pos_label.setText(_fmt_time(pos))
        self.dur_label.setText(_fmt_time(dur))
        if not self._seeking and dur > 0:
            self.seek_slider.setValue(int((pos / dur) * 1000))
        self._update_play_icon(self.engine.is_playing)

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
        cur = self.qm.current_track
        snap_queue, snap_idx = self.qm.snapshot_queue()
        snap = PlaybackSnapshot(
            is_playing=self.engine.is_playing,
            position_sec=self.engine.position_sec,
            duration_sec=self.engine.duration_sec or (cur.duration_sec if cur else 0.0),
            volume=self.engine.volume,
            current_index=snap_idx,
            current_track=cur,
            queue=snap_queue[:100],
            signal_path=self.engine.get_signal_path(),
            server_timestamp=time.time(),
        )
        return snap.to_dict()

    def _resolve_stream_info_for_companion(self, track_id: str) -> Optional[Dict[str, Any]]:
        if track_id in self._stream_meta_by_id:
            return self._stream_meta_by_id[track_id]
        t = next((x for x in self.qm.all_known_tracks() if x.id == track_id), None)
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
        elif action == "shuffle":
            self.toggle_shuffle()
        elif action == "repeat":
            self.cycle_repeat()
        elif action == "seek":
            self.engine.seek(float(payload.get("position_sec", 0)))
        elif action == "play_index":
            idx = int(payload.get("index", 0))
            if idx > 0:
                if idx <= len(self.qm.up_next):
                    track = self.qm.play_up_next_at(idx - 1)
                else:
                    pl_offset = idx - 1 - len(self.qm.up_next)
                    track = self.qm.jump_to_playlist_index(self.qm.current_index + 1 + pl_offset)
                if track:
                    self._play_track(track)
        elif action == "volume":
            self.vol_slider.setValue(int(payload.get("volume", 35)))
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
