"""AuraPlayer Desktop entry point."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from src.ui.main_window import MainWindow


def _load_bundled_fonts() -> str:
    """Load bundled Inter Google Font TTFs so typography is crisp across all Windows PCs."""
    candidates = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / "assets" / "fonts")
    candidates.append(Path(__file__).resolve().parents[1] / "assets" / "fonts")

    loaded_family = ""
    for font_dir in candidates:
        if not font_dir.exists():
            continue
        for ttf in sorted(font_dir.glob("*.ttf")):
            fid = QFontDatabase.addApplicationFont(str(ttf))
            if fid != -1 and not loaded_family:
                fams = QFontDatabase.applicationFontFamilies(fid)
                if fams:
                    loaded_family = fams[0]
        if loaded_family:
            break
    return loaded_family or "Segoe UI"


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("AuraPlayer")
    app.setOrganizationName("AuraPlayerOpenSource")

    family = _load_bundled_fonts()
    base_font = QFont(family, 10)
    base_font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(base_font)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
