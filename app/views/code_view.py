"""Seçilen kaynak kodu gösteren ekran."""
from __future__ import annotations

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QVBoxLayout, QWidget


class CodeView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = QLabel("Henüz dosya seçilmedi. Soldaki 'Dosya Aç' ile bir .py dosyası seçin.")
        self.editor = QPlainTextEdit(readOnly=True)
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))

        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addWidget(self.editor)

    def show_source(self, name: str, code: str) -> None:
        self.title.setText(name)
        self.editor.setPlainText(code)
