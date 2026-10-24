"""Uygulamanın giriş noktası: python -m app.main"""
from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication
from qt_material import apply_stylesheet

from app.controllers.analysis_controller import AnalysisController
from app.views.main_window import MainWindow


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = QApplication(sys.argv)
    apply_stylesheet(app, theme="light_blue.xml")

    window = MainWindow()
    controller = AnalysisController(window)  # noqa: F841  (pencere kapanana kadar yaşar)
    window.show()
    if len(sys.argv) > 1:
        window.file_selected.emit(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
