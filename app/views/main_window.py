"""Ana pencere: solda menü, sağda ekranlar."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from app.views.code_view import CodeView
from app.views.graph_view import GraphView
from app.views.metrics_view import MetricsView


def _placeholder(text: str) -> QLabel:
    label = QLabel(f"{text}\n\nYakında (Kişi A'nın RL ve ölçüm modülleri bağlanınca).")
    label.setWordWrap(True)
    return label


class MainWindow(QMainWindow):
    file_selected = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("RL ile Otomatik Test Üretimi")
        self.resize(1200, 750)

        self.code_view = CodeView()
        self.graph_view = GraphView()
        self.metrics_view = MetricsView()

        self.stack = QStackedWidget()
        self.menu = QListWidget()
        self.menu.setFixedWidth(190)
        for name, page in [
            ("Kaynak Kod", self.code_view),
            ("Çağrı Grafiği", self.graph_view),
            ("Metrikler", self.metrics_view),
            ("RL Eğitimi", _placeholder("RL eğitimi ekranı (#19)")),
            ("Sonuçlar", _placeholder("Cover rate, mutation score ve rapor ekranları (#16, #17, #24)")),
        ]:
            self.menu.addItem(name)
            self.stack.addWidget(page)
        self.menu.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.menu.setCurrentRow(0)

        open_button = QPushButton("Dosya Aç")
        open_button.clicked.connect(self.ask_open_file)

        left = QVBoxLayout()
        left.addWidget(open_button)
        left.addWidget(self.menu)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addLayout(left)
        layout.addWidget(self.stack, stretch=1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Hazır")

    def ask_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Python dosyası seç", "", "Python (*.py)")
        if path:
            self.file_selected.emit(path)

    def show_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)

    def set_status(self, text: str) -> None:
        self.statusBar().showMessage(text)
