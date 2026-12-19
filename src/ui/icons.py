"""Crisp HiDPI vector icons drawn with QPainter so Windows emojis never appear in controls."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _render_icon(draw_fn, size: int = 20, color: str = "#EEF1FF") -> QIcon:
    """Render a vector icon at 2x resolution for crisp HiDPI display."""
    dpr = 2
    px = QPixmap(size * dpr, size * dpr)
    px.fill(Qt.transparent)
    px.setDevicePixelRatio(dpr)

    p = QPainter(px)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    draw_fn(p, float(size), QColor(color))
    p.end()
    return QIcon(px)


def icon_play(size: int = 20, color: str = "#FFFFFF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        # Optical center offset slightly right
        path = QPainterPath()
        x0, x1 = s * 0.30, s * 0.80
        y0, ym, y1 = s * 0.20, s * 0.50, s * 0.80
        path.moveTo(x0, y0)
        path.lineTo(x1, ym)
        path.lineTo(x0, y1)
        path.closeSubpath()
        p.drawPath(path)

    return _render_icon(_draw, size, color)


def icon_pause(size: int = 20, color: str = "#FFFFFF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        w = s * 0.19
        h = s * 0.58
        y = s * 0.21
        r = w * 0.45
        p.drawRoundedRect(QRectF(s * 0.26, y, w, h), r, r)
        p.drawRoundedRect(QRectF(s * 0.55, y, w, h), r, r)

    return _render_icon(_draw, size, color)


def icon_prev(size: int = 18, color: str = "#EEF1FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        bar_w = s * 0.12
        bar_h = s * 0.56
        y0 = s * 0.22
        p.drawRoundedRect(QRectF(s * 0.20, y0, bar_w, bar_h), bar_w * 0.45, bar_w * 0.45)

        tri = QPainterPath()
        tri.moveTo(s * 0.78, y0)
        tri.lineTo(s * 0.38, s * 0.50)
        tri.lineTo(s * 0.78, y0 + bar_h)
        tri.closeSubpath()
        p.drawPath(tri)

    return _render_icon(_draw, size, color)


def icon_next(size: int = 18, color: str = "#EEF1FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        bar_w = s * 0.12
        bar_h = s * 0.56
        y0 = s * 0.22
        p.drawRoundedRect(QRectF(s * 0.68, y0, bar_w, bar_h), bar_w * 0.45, bar_w * 0.45)

        tri = QPainterPath()
        tri.moveTo(s * 0.22, y0)
        tri.lineTo(s * 0.62, s * 0.50)
        tri.lineTo(s * 0.22, y0 + bar_h)
        tri.closeSubpath()
        p.drawPath(tri)

    return _render_icon(_draw, size, color)


def icon_shuffle(size: int = 18, color: str = "#9AA3C2") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.095, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        # Bottom-left to top-right curve
        p1 = QPainterPath()
        p1.moveTo(s * 0.16, s * 0.72)
        p1.cubicTo(s * 0.44, s * 0.72, s * 0.48, s * 0.28, s * 0.78, s * 0.28)
        p.drawPath(p1)

        # Top-left to bottom-right curve
        p2 = QPainterPath()
        p2.moveTo(s * 0.16, s * 0.28)
        p2.cubicTo(s * 0.44, s * 0.28, s * 0.48, s * 0.72, s * 0.78, s * 0.72)
        p.drawPath(p2)

        # Arrowheads
        ah = s * 0.13
        p.drawLine(QPointF(s * 0.70, s * 0.28 - ah), QPointF(s * 0.82, s * 0.28))
        p.drawLine(QPointF(s * 0.70, s * 0.28 + ah), QPointF(s * 0.82, s * 0.28))

        p.drawLine(QPointF(s * 0.70, s * 0.72 - ah), QPointF(s * 0.82, s * 0.72))
        p.drawLine(QPointF(s * 0.70, s * 0.72 + ah), QPointF(s * 0.82, s * 0.72))

    return _render_icon(_draw, size, color)


def icon_repeat(size: int = 18, color: str = "#9AA3C2", repeat_one: bool = False) -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.095, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        # Top path going right
        top = QPainterPath()
        top.moveTo(s * 0.20, s * 0.44)
        top.lineTo(s * 0.20, s * 0.34)
        top.quadTo(s * 0.20, s * 0.24, s * 0.32, s * 0.24)
        top.lineTo(s * 0.78, s * 0.24)
        p.drawPath(top)

        # Top right arrowhead
        ah = s * 0.11
        p.drawLine(QPointF(s * 0.69, s * 0.24 - ah), QPointF(s * 0.80, s * 0.24))
        p.drawLine(QPointF(s * 0.69, s * 0.24 + ah), QPointF(s * 0.80, s * 0.24))

        # Bottom path going left
        bot = QPainterPath()
        bot.moveTo(s * 0.80, s * 0.56)
        bot.lineTo(s * 0.80, s * 0.66)
        bot.quadTo(s * 0.80, s * 0.76, s * 0.68, s * 0.76)
        bot.lineTo(s * 0.22, s * 0.76)
        p.drawPath(bot)

        # Bottom left arrowhead
        p.drawLine(QPointF(s * 0.31, s * 0.76 - ah), QPointF(s * 0.20, s * 0.76))
        p.drawLine(QPointF(s * 0.31, s * 0.76 + ah), QPointF(s * 0.20, s * 0.76))

        if repeat_one:
            font = QFont("Segoe UI", max(6, int(s * 0.36)))
            font.setBold(True)
            p.setFont(font)
            p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, "1")

    return _render_icon(_draw, size, color)


def icon_volume(level: int = 80, size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(c)

        # Speaker body + cone
        spk = QPainterPath()
        spk.moveTo(s * 0.14, s * 0.39)
        spk.lineTo(s * 0.30, s * 0.39)
        spk.lineTo(s * 0.49, s * 0.23)
        spk.lineTo(s * 0.49, s * 0.77)
        spk.lineTo(s * 0.30, s * 0.61)
        spk.lineTo(s * 0.14, s * 0.61)
        spk.closeSubpath()
        p.drawPath(spk)

        pen = QPen(c, s * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        if level <= 0:
            p.drawLine(QPointF(s * 0.62, s * 0.38), QPointF(s * 0.84, s * 0.62))
            p.drawLine(QPointF(s * 0.84, s * 0.38), QPointF(s * 0.62, s * 0.62))
        else:
            p.drawArc(QRectF(s * 0.48, s * 0.34, s * 0.22, s * 0.32), -50 * 16, 100 * 16)
            if level > 45:
                p.drawArc(QRectF(s * 0.54, s * 0.22, s * 0.32, s * 0.56), -50 * 16, 100 * 16)

    return _render_icon(_draw, size, color)


def icon_queue(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.095, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(s * 0.18, s * 0.27), QPointF(s * 0.82, s * 0.27))
        p.drawLine(QPointF(s * 0.18, s * 0.50), QPointF(s * 0.82, s * 0.50))
        p.drawLine(QPointF(s * 0.18, s * 0.73), QPointF(s * 0.54, s * 0.73))

        p.setPen(Qt.NoPen)
        p.setBrush(c)
        tri = QPainterPath()
        tri.moveTo(s * 0.66, s * 0.62)
        tri.lineTo(s * 0.85, s * 0.73)
        tri.lineTo(s * 0.66, s * 0.84)
        tri.closeSubpath()
        p.drawPath(tri)

    return _render_icon(_draw, size, color)


def icon_play_next(size: int = 16, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.10, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(s * 0.16, s * 0.28), QPointF(s * 0.72, s * 0.28))
        p.drawLine(QPointF(s * 0.16, s * 0.52), QPointF(s * 0.52, s * 0.52))
        p.drawLine(QPointF(s * 0.16, s * 0.76), QPointF(s * 0.44, s * 0.76))

        # Plus sign at bottom-right
        p.drawLine(QPointF(s * 0.68, s * 0.54), QPointF(s * 0.68, s * 0.84))
        p.drawLine(QPointF(s * 0.53, s * 0.69), QPointF(s * 0.83, s * 0.69))

    return _render_icon(_draw, size, color)


def icon_brand_diamonds(size: int = 22, color: str = "#FFFFFF") -> QIcon:
    """TIDAL-inspired 4-diamond audiophile geometric mark."""
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        r = s * 0.145
        centers = [
            (s * 0.22, s * 0.36),
            (s * 0.50, s * 0.36),
            (s * 0.78, s * 0.36),
            (s * 0.50, s * 0.64),
        ]
        for cx, cy in centers:
            d = QPainterPath()
            d.moveTo(cx, cy - r)
            d.lineTo(cx + r, cy)
            d.lineTo(cx, cy + r)
            d.lineTo(cx - r, cy)
            d.closeSubpath()
            p.drawPath(d)

    return _render_icon(_draw, size, color)


def icon_home(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.10, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        roof = QPainterPath()
        roof.moveTo(s * 0.16, s * 0.48)
        roof.lineTo(s * 0.50, s * 0.18)
        roof.lineTo(s * 0.84, s * 0.48)
        p.drawPath(roof)

        body = QPainterPath()
        body.moveTo(s * 0.24, s * 0.44)
        body.lineTo(s * 0.24, s * 0.80)
        body.lineTo(s * 0.76, s * 0.80)
        body.lineTo(s * 0.76, s * 0.44)
        p.drawPath(body)

    return _render_icon(_draw, size, color)


def icon_search(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.10, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.46, s * 0.46))
        p.drawLine(QPointF(s * 0.58, s * 0.58), QPointF(s * 0.82, s * 0.82))

    return _render_icon(_draw, size, color)


def icon_music_note(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.10, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(s * 0.38, s * 0.70), QPointF(s * 0.38, s * 0.25))
        p.drawLine(QPointF(s * 0.74, s * 0.62), QPointF(s * 0.74, s * 0.18))
        p.drawLine(QPointF(s * 0.38, s * 0.25), QPointF(s * 0.74, s * 0.18))

        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QRectF(s * 0.22, s * 0.62, s * 0.20, s * 0.16))
        p.drawEllipse(QRectF(s * 0.58, s * 0.54, s * 0.20, s * 0.16))

    return _render_icon(_draw, size, color)


def icon_disc(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.10, Qt.SolidLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
        p.drawEllipse(QRectF(s * 0.41, s * 0.41, s * 0.18, s * 0.18))

    return _render_icon(_draw, size, color)


def icon_broadcast(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.095, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68), 35 * 16, 110 * 16)
        p.drawArc(QRectF(s * 0.28, s * 0.28, s * 0.44, s * 0.44), 35 * 16, 110 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QRectF(s * 0.42, s * 0.56, s * 0.16, s * 0.16))

    return _render_icon(_draw, size, color)


def icon_sliders(size: int = 18, color: str = "#C7D6FF") -> QIcon:
    def _draw(p: QPainter, s: float, c: QColor) -> None:
        pen = QPen(c, s * 0.095, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(s * 0.18, s * 0.28), QPointF(s * 0.82, s * 0.28))
        p.drawLine(QPointF(s * 0.18, s * 0.50), QPointF(s * 0.82, s * 0.50))
        p.drawLine(QPointF(s * 0.18, s * 0.72), QPointF(s * 0.82, s * 0.72))

        p.setBrush(c)
        p.setPen(Qt.NoPen)
        r = s * 0.11
        p.drawEllipse(QPointF(s * 0.36, s * 0.28), r, r)
        p.drawEllipse(QPointF(s * 0.64, s * 0.50), r, r)
        p.drawEllipse(QPointF(s * 0.42, s * 0.72), r, r)

    return _render_icon(_draw, size, color)
