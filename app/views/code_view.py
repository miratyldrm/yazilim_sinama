"""Seçilen kaynak kodu gösteren ekran; dosya seçilmemişken karşılama alanı."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QStackedLayout, QVBoxLayout, QWidget

from app.views.widgets import MUTED


class CodeView(QWidget):
    open_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.editor = QPlainTextEdit(readOnly=True)
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setPointSize(10)
        self.editor.setFont(font)

        self.pages = QStackedLayout(self)
        self.pages.addWidget(self._welcome())
        self.pages.addWidget(self.editor)

    def _welcome(self) -> QWidget:
        page = QWidget()
        page.setObjectName("welcome")
        page.setStyleSheet("#welcome { border: 2px dashed #c7d2fe; border-radius: 12px; }")
        title = QLabel("Analiz için bir Python dosyası seçin")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        hint = QLabel("Çağrı grafiği ve 20'den fazla kod metriği otomatik hesaplanır.\n"
                      ".py dosyasını bu pencereye sürükleyip bırakabilirsiniz.")
        hint.setStyleSheet(f"color: {MUTED};")
        hint.setAlignment(Qt.AlignCenter)
        button = QPushButton("Dosya Aç")
        button.setFixedWidth(180)
        button.clicked.connect(self.open_requested)

        layout = QVBoxLayout(page)
        layout.addStretch()
        for w in (title, hint, button):
            layout.addWidget(w, alignment=Qt.AlignCenter)
        layout.addStretch()
        return page

    def show_source(self, code: str) -> None:
        self.editor.setPlainText(code)
        self.pages.setCurrentWidget(self.editor)
