"""Gemini-inspired Dark Blue-Purple Radial Gradient & Pill Material 3 Theme for Qt6/PySide6."""
from __future__ import annotations

import ctypes
import sys
from io import BytesIO
from typing import Tuple

from PIL import Image


def apply_windows_titlebar_theme(window, is_dark: bool = True) -> None:
    """Apply dark immersive titlebar and matching caption color on Windows 11."""
    if not sys.platform.startswith("win"):
        return
    try:
        hwnd = int(window.winId())
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1 if is_dark else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
        caption_color = ctypes.c_int(0x00120A09 if is_dark else 0x00FAF8F7)
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
    except Exception:
        pass


def extract_accent_hex(image_bytes: bytes, fallback: str = "#7B61FF") -> str:
    """Compute a vibrant accent color from album artwork bytes, clamped for dark UI legibility."""
    try:
        img = Image.open(BytesIO(image_bytes)).convert("RGB").resize((32, 32))
        pixels = list(img.getdata())
        colorful = [
            (r, g, b)
            for (r, g, b) in pixels
            if 95 < (r + g + b) / 3 < 220 and (max(r, g, b) - min(r, g, b)) > 45
        ]
        if not colorful:
            return fallback
        r = sum(p[0] for p in colorful) // len(colorful)
        g = sum(p[1] for p in colorful) // len(colorful)
        b = sum(p[2] for p in colorful) // len(colorful)
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return fallback


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (123, 97, 255)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def build_material3_qss(mode: str = "dark", accent: str = "#7B61FF") -> str:
    r, g, b = _hex_to_rgb(accent)

    if mode == "light":
        canvas_bg = (
            "qradialgradient(cx:0.55, cy:0.35, radius:0.85, fx:0.55, fy:0.35, "
            "stop:0 #EEF2FF, stop:0.55 #F4F5FB, stop:1 #F8F9FC)"
        )
        rail_bg = "rgba(255, 255, 255, 0.86)"
        card_bg = "rgba(255, 255, 255, 0.90)"
        input_bg = "#FFFFFF"
        surface_alt = "#EAEEF7"
        surface_hover = "#DFE6F7"
        border = "rgba(30, 41, 82, 0.12)"
        border_strong = "rgba(78, 134, 248, 0.45)"
        text = "#16192C"
        text_muted = "#5A627A"
        nav_active_bg = (
            "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 rgba(78, 134, 248, 0.18), stop:1 rgba(155, 114, 203, 0.18))"
        )
        nav_active_text = "#3358D4"
        badge_bg = "rgba(78, 134, 248, 0.14)"
        badge_text = "#3358D4"
        player_bg = "rgba(255, 255, 255, 0.92)"
        scroll_handle = "rgba(30, 41, 82, 0.22)"
        side_pill_bg = "#EAEEF7"
    else:
        canvas_bg = (
            "qradialgradient(cx:0.52, cy:0.46, radius:0.74, fx:0.52, fy:0.46, "
            "stop:0 #1E2559, stop:0.32 #151B42, stop:0.65 #0D1024, stop:1 #080911)"
        )
        rail_bg = "rgba(11, 13, 24, 0.80)"
        card_bg = "rgba(19, 22, 38, 0.72)"
        input_bg = "rgba(24, 27, 42, 0.94)"
        surface_alt = "rgba(32, 37, 58, 0.85)"
        surface_hover = "rgba(52, 60, 96, 0.92)"
        border = "rgba(154, 174, 255, 0.14)"
        border_strong = "rgba(128, 152, 255, 0.55)"
        text = "#EEF1FF"
        text_muted = "#9AA3C2"
        nav_active_bg = (
            "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 rgba(78, 134, 248, 0.28), stop:1 rgba(164, 102, 245, 0.26))"
        )
        nav_active_text = "#C7D6FF"
        badge_bg = (
            "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            "stop:0 rgba(78, 134, 248, 0.22), stop:1 rgba(164, 102, 245, 0.22))"
        )
        badge_text = "#B4C9FF"
        player_bg = "rgba(10, 12, 22, 0.90)"
        scroll_handle = "rgba(154, 174, 255, 0.24)"
        side_pill_bg = "rgba(28, 32, 52, 0.85)"

    primary_grad = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 #4E86F8, stop:0.52 #7563F6, stop:1 #A466F5)"
    )
    primary_grad_hover = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 #6295FF, stop:0.52 #8877FF, stop:1 #B67CFF)"
    )
    primary_grad_pressed = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 #3D73E3, stop:0.52 #614FE0, stop:1 #8D50DE)"
    )

    return f"""
    QMainWindow, QDialog {{
        background-color: #080911;
        color: {text};
    }}

    QWidget#MainCanvas {{
        background: {canvas_bg};
        color: {text};
        font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
        font-size: 13px;
    }}

    QStackedWidget, QStackedWidget > QWidget {{
        background: transparent;
        color: {text};
        font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
        font-size: 13px;
    }}

    QLabel, QCheckBox {{
        background: transparent;
        color: {text};
        font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    }}

    QFrame#NavRail {{
        background-color: {rail_bg};
        border-right: 1px solid {border};
    }}

    QFrame#Card {{
        background-color: {card_bg};
        border: 1px solid {border};
        border-radius: 22px;
    }}

    QFrame#PlayerBar {{
        background-color: {player_bg};
        border-top: 1px solid {border};
    }}

    QLabel#BrandTitle {{
        font-size: 22px;
        font-weight: 700;
        color: {text};
        letter-spacing: -0.3px;
    }}

    QLabel#Heading {{
        font-size: 26px;
        font-weight: 500;
        color: {text};
        letter-spacing: -0.4px;
    }}

    QLabel#Subheading {{
        font-size: 14px;
        font-weight: 600;
        color: {text};
    }}

    QLabel#Muted {{
        color: {text_muted};
        font-size: 12px;
    }}

    QLabel#SignalBadge {{
        background: {badge_bg};
        color: {badge_text};
        border: 1px solid rgba(138, 180, 248, 0.25);
        border-radius: 11px;
        padding: 3px 12px;
        font-size: 11px;
        font-weight: 600;
    }}

    QLabel#ArtBox {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #232B5C, stop:1 #3A2566);
        color: #C7D6FF;
        border: 1px solid {border};
        border-radius: 14px;
        font-size: 22px;
    }}

    QPushButton {{
        background-color: {surface_alt};
        color: {text};
        border: 1px solid {border};
        border-radius: 18px;
        min-height: 36px;
        padding: 0px 18px;
        font-weight: 500;
        font-size: 13px;
    }}

    QPushButton:hover {{
        background-color: {surface_hover};
        border: 1px solid {border_strong};
    }}

    QPushButton:pressed {{
        background-color: rgba({r}, {g}, {b}, 0.28);
    }}

    QPushButton#PrimaryBtn {{
        background: {primary_grad};
        color: #FFFFFF;
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 20px;
        min-height: 40px;
        padding: 0px 22px;
        font-weight: 600;
        font-size: 13px;
    }}

    QPushButton#PrimaryBtn:hover {{
        background: {primary_grad_hover};
        border: 1px solid rgba(255, 255, 255, 0.28);
    }}

    QPushButton#PrimaryBtn:pressed {{
        background: {primary_grad_pressed};
    }}

    QPushButton#CircleBtn {{
        background-color: {surface_alt};
        color: {text};
        border: 1px solid {border};
        border-radius: 20px;
        min-width: 40px;
        max-width: 40px;
        min-height: 40px;
        max-height: 40px;
        padding: 0px;
        font-size: 15px;
    }}

    QPushButton#CircleBtn:hover {{
        background-color: {surface_hover};
        border: 1px solid {border_strong};
    }}

    QPushButton#PlayCircleBtn {{
        background: {primary_grad};
        color: #FFFFFF;
        border: 1px solid rgba(255, 255, 255, 0.22);
        border-radius: 23px;
        min-width: 46px;
        max-width: 46px;
        min-height: 46px;
        max-height: 46px;
        padding: 0px;
    }}

    QPushButton#PlayCircleBtn:hover {{
        background: {primary_grad_hover};
        border: 1px solid rgba(255, 255, 255, 0.36);
    }}

    QPushButton#PlayCircleBtn:pressed {{
        background: {primary_grad_pressed};
    }}

    QPushButton#TransportBtn {{
        background-color: rgba(154, 174, 255, 0.08);
        color: {text};
        border: 1px solid rgba(154, 174, 255, 0.14);
        border-radius: 18px;
        min-width: 36px;
        max-width: 36px;
        min-height: 36px;
        max-height: 36px;
        padding: 0px;
    }}

    QPushButton#TransportBtn:hover {{
        background-color: {surface_hover};
        border: 1px solid {border_strong};
    }}

    QPushButton#TransportBtn:pressed {{
        background-color: rgba({r}, {g}, {b}, 0.28);
    }}

    QPushButton#IconToggleBtn {{
        background-color: transparent;
        color: {text_muted};
        border: 1px solid transparent;
        border-radius: 17px;
        min-width: 34px;
        max-width: 34px;
        min-height: 34px;
        max-height: 34px;
        padding: 0px;
    }}

    QPushButton#IconToggleBtn:hover {{
        background-color: rgba(138, 180, 248, 0.14);
        border: 1px solid rgba(138, 180, 248, 0.20);
        color: {text};
    }}

    QPushButton#IconToggleBtn[active="true"] {{
        background: {nav_active_bg};
        border: 1px solid rgba(138, 180, 248, 0.42);
        color: {nav_active_text};
    }}

    QPushButton#QueuePillBtn {{
        background-color: rgba(154, 174, 255, 0.08);
        color: {text_muted};
        border: 1px solid {border};
        border-radius: 16px;
        min-height: 32px;
        max-height: 32px;
        padding: 0px 12px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#QueuePillBtn:hover {{
        background-color: {surface_hover};
        border: 1px solid {border_strong};
        color: {text};
    }}

    QPushButton#QueuePillBtn[active="true"] {{
        background: {nav_active_bg};
        border: 1px solid rgba(138, 180, 248, 0.42);
        color: {nav_active_text};
    }}

    QPushButton#RowActionBtn {{
        background-color: rgba(154, 174, 255, 0.10);
        color: {text};
        border: 1px solid rgba(154, 174, 255, 0.22);
        border-radius: 14px;
        min-height: 28px;
        max-height: 28px;
        padding: 0px 12px;
        font-size: 11.5px;
        font-weight: 600;
    }}

    QPushButton#RowActionBtn:hover {{
        background: {nav_active_bg};
        border: 1px solid rgba(138, 180, 248, 0.45);
        color: {text};
    }}

    QPushButton#RowDangerBtn {{
        background-color: transparent;
        color: {text_muted};
        border: 1px solid transparent;
        border-radius: 13px;
        min-width: 26px;
        max-width: 26px;
        min-height: 26px;
        max-height: 26px;
        padding: 0px;
        font-size: 13px;
        font-weight: 600;
    }}

    QPushButton#RowDangerBtn:hover {{
        background-color: rgba(255, 107, 129, 0.20);
        border: 1px solid rgba(255, 107, 129, 0.45);
        color: #FFB4BE;
    }}

    QLabel#TrackTitle {{
        font-size: 13px;
        font-weight: 600;
        color: {text};
    }}

    QLabel#TrackMeta {{
        font-size: 11.5px;
        color: {text_muted};
    }}

    QLabel#TrackDur {{
        font-size: 11.5px;
        color: {text_muted};
        padding-right: 4px;
    }}

    QLabel#SectionLabel {{
        font-size: 12px;
        font-weight: 700;
        color: {badge_text};
        letter-spacing: 0.4px;
        padding-top: 4px;
    }}

    QMenu {{
        background-color: #151930;
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 12px;
        padding: 6px;
    }}

    QMenu::item {{
        padding: 8px 18px;
        border-radius: 8px;
        font-size: 12.5px;
    }}

    QMenu::item:selected {{
        background: {nav_active_bg};
        color: {nav_active_text};
    }}

    QScrollArea#HomeScroll, QScrollArea#HomeScroll > QWidget > QWidget {{
        background: transparent;
        border: none;
    }}

    QFrame#TrackCard {{
        background-color: {card_bg};
        border: 1px solid {border};
        border-radius: 18px;
    }}

    QPushButton#CardArtBtn {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #232B5C, stop:1 #3A2566);
        color: #C7D6FF;
        border: 1.5px solid rgba(154, 174, 255, 0.14);
        border-radius: 14px;
        min-width: 148px;
        max-width: 148px;
        min-height: 148px;
        max-height: 148px;
        padding: 0px;
        font-size: 32px;
    }}

    QPushButton#CardArtBtn:hover {{
        border: 1.5px solid #8D84FF;
    }}

    QPushButton#CardTitleBtn {{
        background: transparent;
        border: none;
        border-radius: 4px;
        min-height: 20px;
        max-height: 20px;
        padding: 0px;
        text-align: left;
        font-size: 13px;
        font-weight: 600;
        color: {text};
    }}

    QPushButton#CardTitleBtn:hover {{
        background: transparent;
        border: none;
        color: #C7D6FF;
        text-decoration: underline;
    }}

    QPushButton#ArtistLinkBtn {{
        background: transparent;
        border: none;
        border-radius: 4px;
        min-height: 18px;
        max-height: 18px;
        padding: 0px;
        text-align: left;
        font-size: 11.5px;
        font-weight: 500;
        color: {text_muted};
    }}

    QPushButton#ArtistLinkBtn:hover {{
        background: transparent;
        border: none;
        color: #9CB8FF;
        text-decoration: underline;
    }}

    QLabel#ArtistAvatar {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2B3678, stop:1 #4C2F85);
        color: #E2E8FF;
        border: 2px solid rgba(154, 174, 255, 0.28);
        border-radius: 56px;
        font-size: 34px;
        font-weight: 700;
    }}

    QLabel#HomeSectionTitle {{
        font-size: 19px;
        font-weight: 700;
        color: {text};
        letter-spacing: -0.2px;
        padding-top: 6px;
    }}

    QListView#SuggestPopup {{
        background-color: #14182D;
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 16px;
        padding: 6px;
        outline: none;
        font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
        font-size: 13px;
    }}

    QListView#SuggestPopup::item {{
        padding: 9px 14px;
        border-radius: 10px;
        color: {text};
    }}

    QListView#SuggestPopup::item:hover {{
        background-color: rgba(138, 180, 248, 0.12);
    }}

    QListView#SuggestPopup::item:selected {{
        background: {nav_active_bg};
        color: {nav_active_text};
        font-weight: 600;
    }}

    QPushButton#NavBtn {{
        background-color: transparent;
        color: {text_muted};
        border: 1px solid transparent;
        border-radius: 19px;
        min-height: 38px;
        padding: 0px 16px;
        text-align: left;
        font-weight: 500;
        font-size: 13px;
    }}

    QPushButton#NavBtn:hover {{
        background-color: rgba(138, 180, 248, 0.10);
        color: {text};
        border: 1px solid rgba(138, 180, 248, 0.12);
    }}

    QPushButton#NavBtn[active="true"] {{
        background: {nav_active_bg};
        color: {nav_active_text};
        border: 1px solid rgba(138, 180, 248, 0.28);
        font-weight: 600;
    }}

    QPushButton#SidePillBtn {{
        background-color: {side_pill_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 18px;
        min-height: 36px;
        padding: 0px 14px;
        font-size: 12px;
        font-weight: 500;
    }}

    QPushButton#SidePillBtn:hover {{
        background-color: {surface_hover};
        border: 1px solid {border_strong};
    }}

    QLineEdit, QPlainTextEdit {{
        background-color: {input_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 18px;
        padding: 8px 16px;
        font-size: 13px;
        selection-background-color: #6B63F6;
        selection-color: #FFFFFF;
    }}

    QLineEdit {{
        border-radius: 21px;
        min-height: 42px;
        padding: 0px 18px;
    }}

    QLineEdit:hover, QPlainTextEdit:hover {{
        border: 1px solid rgba(154, 174, 255, 0.30);
    }}

    QLineEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid #8278FF;
    }}

    QComboBox {{
        background-color: {input_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 19px;
        min-height: 38px;
        padding: 0px 16px;
    }}

    QComboBox:hover, QComboBox:focus {{
        border: 1px solid #8278FF;
    }}

    QComboBox::drop-down {{
        border: none;
        width: 28px;
    }}

    QComboBox QAbstractItemView {{
        background-color: #151829;
        color: {text};
        border: 1px solid {border};
        border-radius: 12px;
        selection-background-color: rgba(117, 99, 246, 0.35);
        outline: none;
        padding: 4px;
    }}

    QListWidget {{
        background-color: {card_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 22px;
        outline: none;
        padding: 10px;
    }}

    QListWidget::item {{
        padding: 6px 10px;
        margin: 2px 0px;
        border-radius: 14px;
        border: 1px solid transparent;
        color: {text};
    }}

    QListWidget::item:hover {{
        background-color: rgba(138, 180, 248, 0.10);
        border: 1px solid rgba(138, 180, 248, 0.14);
    }}

    QListWidget::item:selected {{
        background: {nav_active_bg};
        color: {nav_active_text};
        border: 1px solid rgba(138, 180, 248, 0.30);
        font-weight: 600;
    }}

    QSlider::groove:horizontal {{
        height: 5px;
        background: rgba(154, 174, 255, 0.18);
        border-radius: 2px;
    }}

    QSlider::sub-page:horizontal {{
        background: {primary_grad};
        border-radius: 2px;
    }}

    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 2px solid #7563F6;
        width: 14px;
        height: 14px;
        margin: -6px 0px;
        border-radius: 8px;
    }}

    QSlider::handle:horizontal:hover {{
        background: #E2E8FF;
        border: 2px solid #A466F5;
    }}

    QCheckBox {{
        spacing: 10px;
        font-weight: 500;
        padding: 4px 0px;
    }}

    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border-radius: 6px;
        border: 1px solid {border_strong};
        background-color: {input_bg};
    }}

    QCheckBox::indicator:checked {{
        background: {primary_grad};
        border: 1px solid #968CFF;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 6px 2px;
    }}

    QScrollBar::handle:vertical {{
        background: {scroll_handle};
        border-radius: 4px;
        min-height: 28px;
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    """
