"""TIDAL-inspired Audiophile Pure-Black, Cyan & Gold Desktop Theme for Qt6/PySide6."""
from __future__ import annotations

import ctypes
import sys
from io import BytesIO
from typing import Tuple

from PIL import Image


def apply_windows_titlebar_theme(window, is_dark: bool = True) -> None:
    """Apply pure-black immersive titlebar and matching caption color on Windows 11."""
    if not sys.platform.startswith("win"):
        return
    try:
        hwnd = int(window.winId())
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1 if is_dark else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
        # COLORREF is 0x00BBGGRR: #000000 for TIDAL pure black dark, #FFFFFF for light
        caption_color = ctypes.c_int(0x00000000 if is_dark else 0x00FFFFFF)
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption_color), ctypes.sizeof(caption_color))
    except Exception:
        pass


def extract_accent_hex(image_bytes: bytes, fallback: str = "#00FFFF") -> str:
    """Compute a vibrant accent color from album artwork bytes, clamped for dark UI legibility."""
    try:
        img = Image.open(BytesIO(image_bytes)).convert("RGB").resize((32, 32))
        pixels = list(img.getdata())
        colorful = [
            (r, g, b)
            for (r, g, b) in pixels
            if 95 < (r + g + b) / 3 < 225 and (max(r, g, b) - min(r, g, b)) > 45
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
        return (0, 255, 255)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def build_material3_qss(mode: str = "dark", accent: str = "#00FFFF") -> str:
    """Generate TIDAL-inspired QSS stylesheet (keeps function name for compatibility)."""
    if mode == "light":
        canvas_bg = "#FFFFFF"
        rail_bg = "#F5F5F7"
        player_bg = "#F8F8FA"
        card_bg = "#F5F5F7"
        elevated_bg = "#ECECEF"
        input_bg = "#F2F2F5"
        surface_hover = "#E6E6EB"
        border = "#E2E2E8"
        border_strong = "#C8C8D2"
        text = "#0E0E10"
        text_secondary = "#5A5A64"
        text_muted = "#7C7C86"
        cyan = "#0099AA"
        gold = "#B88914"
        gold_bg = "rgba(184, 137, 20, 0.14)"
        gold_border = "rgba(184, 137, 20, 0.45)"
        cyan_bg = "rgba(0, 153, 170, 0.12)"
        cyan_border = "rgba(0, 153, 170, 0.40)"
        play_btn_bg = "#0E0E10"
        play_btn_hover = "#26262B"
        primary_bg = "#0E0E10"
        primary_fg = "#FFFFFF"
        primary_hover = "#2A2A30"
        nav_active_bg = "rgba(0, 0, 0, 0.06)"
        scroll_handle = "rgba(0, 0, 0, 0.18)"
        popup_bg = "#FFFFFF"
        slider_groove = "rgba(0, 0, 0, 0.14)"
        slider_fill = "#0E0E10"
    else:
        canvas_bg = "#000000"
        rail_bg = "#111111"
        player_bg = "#141414"
        card_bg = "#161616"
        elevated_bg = "#1E1E1E"
        input_bg = "#1A1A1A"
        surface_hover = "#262626"
        border = "#222222"
        border_strong = "#383838"
        text = "#FFFFFF"
        text_secondary = "#A0A0A6"
        text_muted = "#6E6E76"
        cyan = "#00FFFF"
        gold = "#E5B94C"
        gold_bg = "rgba(229, 185, 76, 0.14)"
        gold_border = "rgba(229, 185, 76, 0.50)"
        cyan_bg = "rgba(0, 255, 255, 0.10)"
        cyan_border = "rgba(0, 255, 255, 0.40)"
        play_btn_bg = "#FFFFFF"
        play_btn_hover = "#E4E4E8"
        primary_bg = "#FFFFFF"
        primary_fg = "#000000"
        primary_hover = "#E6E6EA"
        nav_active_bg = "rgba(255, 255, 255, 0.07)"
        scroll_handle = "rgba(255, 255, 255, 0.18)"
        popup_bg = "#191919"
        slider_groove = "rgba(255, 255, 255, 0.18)"
        slider_fill = "#FFFFFF"

    font_stack = '"Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif'

    return f"""
    QMainWindow, QDialog {{
        background-color: {canvas_bg};
        color: {text};
        font-family: {font_stack};
    }}

    QWidget#MainCanvas {{
        background-color: {canvas_bg};
        color: {text};
        font-family: {font_stack};
        font-size: 13px;
    }}

    QStackedWidget, QStackedWidget > QWidget {{
        background: transparent;
        color: {text};
        font-family: {font_stack};
        font-size: 13px;
    }}

    QLabel, QCheckBox {{
        background: transparent;
        color: {text};
        font-family: {font_stack};
    }}

    /* ---------------------------------------------------- Left Sidebar */
    QFrame#NavRail {{
        background-color: {rail_bg};
        border-right: 1px solid {border};
    }}

    QLabel#BrandTitle {{
        font-size: 15px;
        font-weight: 700;
        color: {text};
        letter-spacing: 2.2px;
    }}

    QLabel#BrandTierPill {{
        background-color: {gold_bg};
        color: {gold};
        border: 1px solid {gold_border};
        border-radius: 4px;
        padding: 2px 7px;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.8px;
    }}

    QLabel#NavSectionHeader {{
        color: {text_muted};
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.4px;
        padding: 12px 12px 4px 12px;
    }}

    QPushButton#NavBtn {{
        background-color: transparent;
        color: {text_secondary};
        border: none;
        border-left: 3px solid transparent;
        border-radius: 6px;
        min-height: 36px;
        padding: 0px 14px;
        text-align: left;
        font-weight: 500;
        font-size: 13px;
    }}

    QPushButton#NavBtn:hover {{
        background-color: rgba(255, 255, 255, 0.05);
        color: {text};
    }}

    QPushButton#NavBtn[active="true"] {{
        background-color: {nav_active_bg};
        color: {text};
        border-left: 3px solid {cyan};
        font-weight: 600;
    }}

    QPushButton#SidePillBtn {{
        background-color: {elevated_bg};
        color: {text_secondary};
        border: 1px solid {border};
        border-radius: 8px;
        min-height: 34px;
        padding: 0px 12px;
        font-size: 12px;
        font-weight: 500;
        text-align: left;
    }}

    QPushButton#SidePillBtn:hover {{
        background-color: {surface_hover};
        border: 1px solid {border_strong};
        color: {text};
    }}

    QPushButton#SidePillBtn[connected="true"] {{
        border: 1px solid {cyan_border};
        color: {text};
    }}

    /* ---------------------------------------------------- Surfaces & Typography */
    QFrame#Card {{
        background-color: {card_bg};
        border: 1px solid {border};
        border-radius: 12px;
    }}

    QFrame#PlayerBar {{
        background-color: {player_bg};
        border-top: 1px solid {border};
    }}

    QLabel#Heading {{
        font-size: 28px;
        font-weight: 700;
        color: {text};
        letter-spacing: -0.6px;
    }}

    QLabel#HomeSectionTitle {{
        font-size: 20px;
        font-weight: 700;
        color: {text};
        letter-spacing: -0.3px;
        padding-top: 4px;
    }}

    QLabel#Subheading {{
        font-size: 13.5px;
        font-weight: 600;
        color: {text};
    }}

    QLabel#Muted {{
        color: {text_secondary};
        font-size: 12px;
    }}

    QLabel#SectionLabel {{
        font-size: 11px;
        font-weight: 700;
        color: {text_muted};
        letter-spacing: 1.2px;
        padding-top: 6px;
    }}

    QLabel#ArtBox {{
        background-color: {elevated_bg};
        color: {text_muted};
        border: 1px solid {border};
        border-radius: 6px;
        font-size: 20px;
    }}

    QLabel#ArtistAvatar {{
        background-color: {elevated_bg};
        color: {text};
        border: 2px solid {border_strong};
        border-radius: 56px;
        font-size: 36px;
        font-weight: 700;
    }}

    /* ---------------------------------------------------- TIDAL Quality Badges */
    QPushButton#QualityBadge {{
        background-color: {cyan_bg};
        color: {cyan};
        border: 1px solid {cyan_border};
        border-radius: 4px;
        min-height: 22px;
        max-height: 22px;
        padding: 0px 8px;
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.9px;
    }}

    QPushButton#QualityBadge:hover {{
        background-color: rgba(0, 255, 255, 0.18);
    }}

    QPushButton#QualityBadge[tier="max"] {{
        background-color: {gold_bg};
        color: {gold};
        border: 1px solid {gold_border};
    }}

    QPushButton#QualityBadge[tier="max"]:hover {{
        background-color: rgba(229, 185, 76, 0.24);
    }}

    /* ---------------------------------------------------- Buttons */
    QPushButton {{
        background-color: {elevated_bg};
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 18px;
        min-height: 36px;
        padding: 0px 18px;
        font-weight: 600;
        font-size: 12.5px;
    }}

    QPushButton:hover {{
        background-color: {surface_hover};
        border: 1px solid {text_muted};
    }}

    QPushButton:pressed {{
        background-color: {border};
    }}

    QPushButton#PrimaryBtn {{
        background-color: {primary_bg};
        color: {primary_fg};
        border: none;
        border-radius: 19px;
        min-height: 38px;
        padding: 0px 22px;
        font-weight: 700;
        font-size: 13px;
    }}

    QPushButton#PrimaryBtn:hover {{
        background-color: {primary_hover};
    }}

    QPushButton#PrimaryBtn:pressed {{
        background-color: #CCCCCC;
    }}

    /* TIDAL Signature Monochrome White Play Circle */
    QPushButton#PlayCircleBtn {{
        background-color: {play_btn_bg};
        color: {primary_fg};
        border: none;
        border-radius: 21px;
        min-width: 42px;
        max-width: 42px;
        min-height: 42px;
        max-height: 42px;
        padding: 0px;
    }}

    QPushButton#PlayCircleBtn:hover {{
        background-color: {play_btn_hover};
    }}

    QPushButton#TransportBtn {{
        background-color: transparent;
        color: {text};
        border: none;
        border-radius: 17px;
        min-width: 34px;
        max-width: 34px;
        min-height: 34px;
        max-height: 34px;
        padding: 0px;
    }}

    QPushButton#TransportBtn:hover {{
        background-color: rgba(255, 255, 255, 0.09);
    }}

    QPushButton#IconToggleBtn {{
        background-color: transparent;
        color: {text_secondary};
        border: none;
        border-radius: 16px;
        min-width: 32px;
        max-width: 32px;
        min-height: 32px;
        max-height: 32px;
        padding: 0px;
    }}

    QPushButton#IconToggleBtn:hover {{
        background-color: rgba(255, 255, 255, 0.08);
        color: {text};
    }}

    QPushButton#IconToggleBtn[active="true"] {{
        background-color: {cyan_bg};
        color: {cyan};
    }}

    QPushButton#QueuePillBtn {{
        background-color: transparent;
        color: {text_secondary};
        border: 1px solid {border};
        border-radius: 15px;
        min-height: 30px;
        max-height: 30px;
        padding: 0px 12px;
        font-size: 11.5px;
        font-weight: 600;
    }}

    QPushButton#QueuePillBtn:hover {{
        background-color: {elevated_bg};
        border: 1px solid {border_strong};
        color: {text};
    }}

    QPushButton#QueuePillBtn[active="true"] {{
        background-color: {cyan_bg};
        border: 1px solid {cyan_border};
        color: {cyan};
    }}

    /* ---------------------------------------------------- Track Rows & Links */
    QFrame#TidalRow {{
        background-color: transparent;
        border: none;
        border-bottom: 1px solid rgba(255, 255, 255, 0.06);
        border-radius: 6px;
    }}

    QFrame#TidalRow[hovered="true"] {{
        background-color: rgba(255, 255, 255, 0.06);
    }}

    QLabel#RowIndex {{
        color: {text_muted};
        font-size: 12.5px;
        font-weight: 500;
    }}

    QPushButton#RowPlayBtn {{
        background-color: transparent;
        border: none;
        border-radius: 14px;
        min-width: 28px;
        max-width: 28px;
        min-height: 28px;
        max-height: 28px;
        padding: 0px;
    }}

    QPushButton#RowPlayBtn:hover {{
        background-color: rgba(255, 255, 255, 0.14);
    }}

    QPushButton#RowActionBtn {{
        background-color: rgba(255, 255, 255, 0.06);
        color: {text_secondary};
        border: 1px solid {border_strong};
        border-radius: 13px;
        min-height: 26px;
        max-height: 26px;
        padding: 0px 11px;
        font-size: 11px;
        font-weight: 600;
    }}

    QPushButton#RowActionBtn:hover {{
        background-color: {cyan_bg};
        border: 1px solid {cyan_border};
        color: {cyan};
    }}

    QPushButton#RowDangerBtn {{
        background-color: transparent;
        color: {text_muted};
        border: none;
        border-radius: 13px;
        min-width: 26px;
        max-width: 26px;
        min-height: 26px;
        max-height: 26px;
        padding: 0px;
        font-size: 14px;
        font-weight: 600;
    }}

    QPushButton#RowDangerBtn:hover {{
        background-color: rgba(255, 82, 82, 0.18);
        color: #FF6B6B;
    }}

    QLabel#TrackTitle {{
        font-size: 13.5px;
        font-weight: 600;
        color: {text};
    }}

    QLabel#TrackTitle[playing="true"] {{
        color: {cyan};
    }}

    QLabel#TrackMeta {{
        font-size: 12px;
        color: {text_secondary};
    }}

    QLabel#TrackDur {{
        font-size: 12px;
        color: {text_muted};
        padding-right: 4px;
    }}

    /* ---------------------------------------------------- TIDAL Borderless Cards */
    QFrame#TidalCard {{
        background-color: transparent;
        border: none;
    }}

    QPushButton#CardTitleBtn {{
        background: transparent;
        border: none;
        border-radius: 2px;
        min-height: 20px;
        max-height: 20px;
        padding: 0px;
        text-align: left;
        font-size: 13.5px;
        font-weight: 600;
        color: {text};
    }}

    QPushButton#CardTitleBtn:hover {{
        background: transparent;
        color: {text};
        text-decoration: underline;
    }}

    QPushButton#ArtistLinkBtn {{
        background: transparent;
        border: none;
        border-radius: 2px;
        min-height: 18px;
        max-height: 18px;
        padding: 0px;
        text-align: left;
        font-size: 12px;
        font-weight: 500;
        color: {text_secondary};
    }}

    QPushButton#ArtistLinkBtn:hover {{
        background: transparent;
        color: {cyan};
        text-decoration: underline;
    }}

    /* ---------------------------------------------------- Inputs, Lists, Sliders, Menus */
    QLineEdit, QPlainTextEdit {{
        background-color: {input_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 8px;
        padding: 8px 14px;
        font-size: 13px;
        selection-background-color: {cyan};
        selection-color: #000000;
    }}

    QLineEdit#SearchInput {{
        background-color: {input_bg};
        border: 1px solid {border};
        border-radius: 20px;
        min-height: 40px;
        padding: 0px 18px;
        font-size: 13.5px;
    }}

    QLineEdit#SearchInput:hover {{
        border: 1px solid {border_strong};
    }}

    QLineEdit#SearchInput:focus {{
        border: 1px solid {cyan};
        background-color: {elevated_bg};
    }}

    QLineEdit {{
        min-height: 38px;
        padding: 0px 14px;
    }}

    QLineEdit:hover, QPlainTextEdit:hover {{
        border: 1px solid {border_strong};
    }}

    QLineEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid {cyan};
    }}

    QComboBox {{
        background-color: {input_bg};
        color: {text};
        border: 1px solid {border};
        border-radius: 8px;
        min-height: 36px;
        padding: 0px 14px;
    }}

    QComboBox:hover, QComboBox:focus {{
        border: 1px solid {cyan};
    }}

    QComboBox::drop-down {{
        border: none;
        width: 26px;
    }}

    QComboBox QAbstractItemView {{
        background-color: {popup_bg};
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 8px;
        selection-background-color: {surface_hover};
        outline: none;
        padding: 4px;
    }}

    QListWidget {{
        background-color: transparent;
        color: {text};
        border: none;
        outline: none;
        padding: 0px;
    }}

    QListWidget#PlaylistSidebarList {{
        background-color: {card_bg};
        border: 1px solid {border};
        border-radius: 10px;
        padding: 6px;
    }}

    QListWidget::item {{
        padding: 0px;
        margin: 0px;
        border: none;
        border-radius: 6px;
        color: {text};
    }}

    QListWidget#PlaylistSidebarList::item {{
        padding: 10px 12px;
        margin: 2px 0px;
        border-radius: 6px;
    }}

    QListWidget#PlaylistSidebarList::item:hover {{
        background-color: {elevated_bg};
    }}

    QListWidget#PlaylistSidebarList::item:selected {{
        background-color: {surface_hover};
        color: {cyan};
        font-weight: 600;
    }}

    QListWidget::item:selected {{
        background-color: rgba(255, 255, 255, 0.07);
        color: {text};
    }}

    QScrollArea#HomeScroll, QScrollArea#HomeScroll > QWidget > QWidget {{
        background: transparent;
        border: none;
    }}

    /* Ultra-clean TIDAL thin sliders */
    QSlider::groove:horizontal {{
        height: 3px;
        background: {slider_groove};
        border-radius: 1px;
    }}

    QSlider::sub-page:horizontal {{
        background: {slider_fill};
        border-radius: 1px;
    }}

    QSlider::handle:horizontal {{
        background: {slider_fill};
        border: none;
        width: 11px;
        height: 11px;
        margin: -4px 0px;
        border-radius: 5px;
    }}

    QSlider::handle:horizontal:hover {{
        background: {cyan};
        width: 13px;
        height: 13px;
        margin: -5px 0px;
        border-radius: 6px;
    }}

    QCheckBox {{
        spacing: 10px;
        font-weight: 500;
        padding: 4px 0px;
    }}

    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 4px;
        border: 1px solid {border_strong};
        background-color: {input_bg};
    }}

    QCheckBox::indicator:checked {{
        background-color: {cyan};
        border: 1px solid {cyan};
    }}

    QMenu {{
        background-color: {popup_bg};
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 10px;
        padding: 6px;
    }}

    QMenu::item {{
        padding: 8px 16px;
        border-radius: 6px;
        font-size: 12.5px;
    }}

    QMenu::item:selected {{
        background-color: {surface_hover};
        color: {cyan};
    }}

    QListView#SuggestPopup {{
        background-color: {popup_bg};
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 12px;
        padding: 6px;
        outline: none;
        font-family: {font_stack};
        font-size: 13px;
    }}

    QListView#SuggestPopup::item {{
        padding: 9px 14px;
        border-radius: 8px;
        color: {text};
    }}

    QListView#SuggestPopup::item:hover {{
        background-color: {elevated_bg};
    }}

    QListView#SuggestPopup::item:selected {{
        background-color: {surface_hover};
        color: {cyan};
        font-weight: 600;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 4px 1px;
    }}

    QScrollBar::handle:vertical {{
        background: {scroll_handle};
        border-radius: 3px;
        min-height: 28px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: rgba(255, 255, 255, 0.34);
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    """
