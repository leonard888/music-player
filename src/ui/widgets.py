"""TIDAL-inspired interactive UI widgets & smooth micro-animations for AuraPlayer."""
from __future__ import annotations

import math
from typing import Callable, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QAction, QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.models import Playlist, Track
from src.ui.icons import icon_play, icon_play_next


def rounded_pixmap(pix: QPixmap, size: int = 64, radius: int = 6) -> QPixmap:
    """Scale, center-crop, and round-clip a pixmap cleanly at exact pixel size."""
    scaled = pix.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x_off = max(0, (scaled.width() - size) // 2)
    y_off = max(0, (scaled.height() - size) // 2)
    cropped = scaled.copy(x_off, y_off, size, size)

    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    return out


def fade_in_widget(widget: QWidget, duration_ms: int = 165) -> None:
    """Smooth OutCubic opacity fade-in for TIDAL-like page transitions."""
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
    effect.setOpacity(0.0)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    widget._fade_anim = anim  # keep reference alive until finished

    def _cleanup() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)

    anim.finished.connect(_cleanup)
    anim.start()


class AnimatedEqualizerWidget(QWidget):
    """Live 3-bar TIDAL Cyan animated equalizer for the currently playing track row."""

    def __init__(self, color: str = "#00FFFF", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self._phase = 0.0
        self.setFixedSize(20, 18)
        self._timer = QTimer(self)
        self._timer.setInterval(65)
        self._timer.timeout.connect(self._step)
        self._timer.start()

    def _step(self) -> None:
        self._phase += 0.34
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        w, h = self.width(), self.height()
        bar_w = 3.2
        gap = 3.0
        x0 = (w - (3 * bar_w + 2 * gap)) / 2.0
        phases = (0.0, 1.8, 3.3)
        for i, ph in enumerate(phases):
            amp = 0.25 + 0.72 * (0.5 + 0.5 * math.sin(self._phase + ph))
            bh = max(3.5, h * amp)
            x = x0 + i * (bar_w + gap)
            p.drawRoundedRect(QRectF(x, h - bh, bar_w, bh), 1.5, 1.5)
        p.end()


class HoverCoverWidget(QWidget):
    """Square album cover with TIDAL's animated hover scrim & rising white Play circle."""

    def __init__(
        self,
        size: int = 164,
        radius: int = 6,
        placeholder: str = "♪",
        on_click: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._radius = radius
        self._placeholder = placeholder
        self._on_click = on_click
        self._pixmap: Optional[QPixmap] = None
        self._hover_progress: float = 0.0

        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(165)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

    def set_artwork_bytes(self, data: bytes) -> None:
        pix = QPixmap()
        if pix.loadFromData(data):
            self._pixmap = rounded_pixmap(pix, size=self._size, radius=self._radius)
            self.update()

    def _on_anim_value(self, val) -> None:
        self._hover_progress = float(val)
        self.update()

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_progress)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover_progress)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            if self._on_click:
                self._on_click()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        s = float(self._size)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, s, s), self._radius, self._radius)
        p.setClipPath(clip)

        if self._pixmap is not None:
            p.drawPixmap(0, 0, self._pixmap)
        else:
            p.fillRect(QRectF(0, 0, s, s), QColor("#1C1C1F"))
            p.setPen(QColor("#52525A"))
            f = p.font()
            f.setPointSize(26)
            p.setFont(f)
            p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, self._placeholder)

        # Subtle crisp border
        p.setPen(QColor(255, 255, 255, 24))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, s - 1, s - 1), self._radius, self._radius)

        # Animated TIDAL hover scrim + rising white Play circle
        t = self._hover_progress
        if t > 0.01:
            p.fillRect(QRectF(0, 0, s, s), QColor(0, 0, 0, int(115 * t)))

            btn_d = 40.0 + 4.0 * t
            margin = 12.0
            slide_y = (1.0 - t) * 10.0
            cx = s - margin - btn_d / 2.0
            cy = s - margin - btn_d / 2.0 + slide_y

            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, int(250 * t)))
            p.drawEllipse(QPointF(cx, cy), btn_d / 2.0, btn_d / 2.0)

            # Black play triangle optically centered
            tri = QPainterPath()
            r = btn_d * 0.21
            tri.moveTo(cx - r * 0.65, cy - r * 1.05)
            tri.lineTo(cx + r * 1.15, cy)
            tri.lineTo(cx - r * 0.65, cy + r * 1.05)
            tri.closeSubpath()
            p.setBrush(QColor(0, 0, 0, int(255 * t)))
            p.drawPath(tri)

        p.end()


class TidalTrackCard(QFrame):
    """Borderless TIDAL Home card: animated artwork plays song, artist link opens Artist Page."""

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

        self.setObjectName("TidalCard")
        self.setFixedSize(168, 224)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 4)
        lay.setSpacing(6)

        self.cover = HoverCoverWidget(
            size=164,
            radius=6,
            placeholder="♪",
            on_click=lambda: self._on_play(self.track),
        )
        self.cover.setToolTip(f"Play {track.title}")

        title_text = track.title if len(track.title) <= 23 else track.title[:22].rstrip() + "…"
        self.title_btn = QPushButton(title_text)
        self.title_btn.setObjectName("CardTitleBtn")
        self.title_btn.setCursor(Qt.PointingHandCursor)
        self.title_btn.setToolTip(f"Play {track.title}")
        self.title_btn.clicked.connect(lambda _=False: self._on_play(self.track))

        artist_text = track.artist if len(track.artist) <= 25 else track.artist[:24].rstrip() + "…"
        self.artist_btn = QPushButton(artist_text)
        self.artist_btn.setObjectName("ArtistLinkBtn")
        self.artist_btn.setCursor(Qt.PointingHandCursor)
        self.artist_btn.setToolTip(f"Open artist: {track.artist}")
        self.artist_btn.clicked.connect(
            lambda _=False: self._on_open_artist(self.track.artist, self.track.artist_id)
        )

        lay.addWidget(self.cover, 0, Qt.AlignHCenter)
        lay.addWidget(self.title_btn)
        lay.addWidget(self.artist_btn)

    def set_artwork_bytes(self, data: bytes) -> None:
        self.cover.set_artwork_bytes(data)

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


class TidalCollectionCard(QFrame):
    """Borderless TIDAL card for an artist's Album, Single, or Playlist."""

    def __init__(self, collection: Playlist, on_open: Callable[[Playlist], None]) -> None:
        super().__init__()
        self.collection = collection
        self._on_open = on_open

        self.setObjectName("TidalCard")
        self.setFixedSize(168, 224)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 4)
        lay.setSpacing(6)

        self.cover = HoverCoverWidget(
            size=164,
            radius=6,
            placeholder="♫",
            on_click=lambda: self._on_open(self.collection),
        )
        self.cover.setToolTip(f"Open {collection.name}")

        name_txt = collection.name if len(collection.name) <= 23 else collection.name[:22].rstrip() + "…"
        self.title_btn = QPushButton(name_txt)
        self.title_btn.setObjectName("CardTitleBtn")
        self.title_btn.setCursor(Qt.PointingHandCursor)
        self.title_btn.setToolTip(collection.name)
        self.title_btn.clicked.connect(lambda _=False: self._on_open(self.collection))

        meta_lbl = QLabel(collection.description or "Playlist")
        meta_lbl.setObjectName("TrackMeta")
        meta_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        lay.addWidget(self.cover, 0, Qt.AlignHCenter)
        lay.addWidget(self.title_btn)
        lay.addWidget(meta_lbl)

    def set_artwork_bytes(self, data: bytes) -> None:
        self.cover.set_artwork_bytes(data)


class TidalTrackRow(QFrame):
    """TIDAL-style tracklist row: index morphs to Play on hover, live cyan equalizer when playing."""

    def __init__(
        self,
        index_num: int,
        track: Track,
        subtitle_extra: str = "",
        duration_text: str = "",
        is_playing_track: bool = False,
        on_play: Optional[Callable[[], None]] = None,
        on_open_artist: Optional[Callable[[str, str], None]] = None,
        action_label: str = "Play Next",
        on_action: Optional[Callable[[], None]] = None,
        action_icon_color: str = "#A0A0A6",
        play_icon_color: str = "#FFFFFF",
        is_remove: bool = False,
    ) -> None:
        super().__init__()
        self.setObjectName("TidalRow")
        self._is_playing_track = is_playing_track
        self._on_play = on_play

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 12, 6)
        lay.setSpacing(12)
        lay.setAlignment(Qt.AlignVCenter)

        # Col 1: Index / Hover Play / Live Cyan Equalizer
        self._lead_stack = QStackedWidget()
        self._lead_stack.setFixedSize(30, 30)

        idx_lbl = QLabel(str(index_num))
        idx_lbl.setObjectName("RowIndex")
        idx_lbl.setAlignment(Qt.AlignCenter)

        play_btn = QPushButton()
        play_btn.setObjectName("RowPlayBtn")
        play_btn.setIcon(icon_play(14, play_icon_color))
        play_btn.setIconSize(QSize(14, 14))
        play_btn.setCursor(Qt.PointingHandCursor)
        play_btn.setFocusPolicy(Qt.NoFocus)
        if on_play is not None:
            play_btn.clicked.connect(lambda _=False: on_play())

        self._lead_stack.addWidget(idx_lbl)   # 0: index
        self._lead_stack.addWidget(play_btn)  # 1: hover play
        if is_playing_track:
            eq_wrap = QWidget()
            eq_lay = QHBoxLayout(eq_wrap)
            eq_lay.setContentsMargins(0, 0, 0, 0)
            eq_lay.setAlignment(Qt.AlignCenter)
            eq_lay.addWidget(AnimatedEqualizerWidget("#00FFFF"))
            self._lead_stack.addWidget(eq_wrap)  # 2: active equalizer
            self._lead_stack.setCurrentIndex(2)
        else:
            self._lead_stack.setCurrentIndex(0)

        lay.addWidget(self._lead_stack, 0, Qt.AlignVCenter)

        # Col 2: Title + Clickable Artist Link
        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(2)

        t_lbl = QLabel(track.title)
        t_lbl.setObjectName("TrackTitle")
        t_lbl.setProperty("playing", is_playing_track)
        t_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text_col.addWidget(t_lbl)

        sub_row = QHBoxLayout()
        sub_row.setContentsMargins(0, 0, 0, 0)
        sub_row.setSpacing(6)
        if on_open_artist is not None and track.artist:
            art_btn = QPushButton(track.artist)
            art_btn.setObjectName("ArtistLinkBtn")
            art_btn.setCursor(Qt.PointingHandCursor)
            art_btn.setFocusPolicy(Qt.NoFocus)
            art_btn.setToolTip(f"Open artist: {track.artist}")
            art_btn.clicked.connect(
                lambda _=False: on_open_artist(track.artist, track.artist_id)
            )
            sub_row.addWidget(art_btn, 0, Qt.AlignLeft)
            if subtitle_extra:
                sep = QLabel(f"•  {subtitle_extra}")
                sep.setObjectName("TrackMeta")
                sep.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
                sub_row.addWidget(sep, 1)
            else:
                sub_row.addStretch(1)
        else:
            meta_txt = track.display_artist_album
            if subtitle_extra:
                meta_txt = f"{meta_txt}  •  {subtitle_extra}"
            m_lbl = QLabel(meta_txt)
            m_lbl.setObjectName("TrackMeta")
            m_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            sub_row.addWidget(m_lbl, 1)

        text_col.addLayout(sub_row)
        lay.addLayout(text_col, 1)

        # Col 3: Duration
        if duration_text:
            d_lbl = QLabel(duration_text)
            d_lbl.setObjectName("TrackDur")
            lay.addWidget(d_lbl, 0, Qt.AlignVCenter)

        # Col 4: Play Next / Remove button
        if on_action is not None:
            if is_remove:
                btn = QPushButton("×")
                btn.setObjectName("RowDangerBtn")
                btn.setToolTip("Remove from Up Next")
            else:
                btn = QPushButton(f" {action_label}")
                btn.setObjectName("RowActionBtn")
                btn.setIcon(icon_play_next(13, action_icon_color))
                btn.setIconSize(QSize(13, 13))
                btn.setToolTip("Play this track next (outside current playlist)")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _=False: on_action())
            lay.addWidget(btn, 0, Qt.AlignVCenter)

    def enterEvent(self, event) -> None:
        self.setProperty("hovered", True)
        self.style().unpolish(self)
        self.style().polish(self)
        if not self._is_playing_track and self._on_play is not None:
            self._lead_stack.setCurrentIndex(1)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setProperty("hovered", False)
        self.style().unpolish(self)
        self.style().polish(self)
        if not self._is_playing_track:
            self._lead_stack.setCurrentIndex(0)
        super().leaveEvent(event)
