"""Ana pencere: üstte başlık, solda menü, sağda ekranlar."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QStyle, QVBoxLayout, QWidget,
)

from app.views.code_view import CodeView
from app.views.graph_view import GraphView
from app.views.metrics_view import MetricsView
from app.views.training_view import TrainingView
from app.views.widgets import MUTED, PRIMARY


def _placeholder(text: str) -> QLabel:
    label = QLabel(f"{text}\n\nYakında (Kişi A'nın RL ve ölçüm modülleri bağlanınca).")
    label.setStyleSheet(f"color: {MUTED}; font-size: 14px;")
    label.setWordWrap(True)
    return label


def _dropped_py_file(event: QDragEnterEvent | QDropEvent) -> str | None:
    urls = event.mimeData().urls()
    if len(urls) == 1 and urls[0].toLocalFile().endswith(".py"):
        return urls[0].toLocalFile()
    return None


class MainWindow(QMainWindow):
    file_selected = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("RL ile Otomatik Test Üretimi")
        self.resize(1200, 750)
        self.setAcceptDrops(True)

        self.code_view = CodeView()
        self.code_view.open_requested.connect(self.ask_open_file)
        self.graph_view = GraphView()
        self.metrics_view = MetricsView()
        self.training_view = TrainingView()

        self.stack = QStackedWidget()
        self.menu = QListWidget()
        self.menu.setFixedWidth(200)
        self.menu.setIconSize(QSize(20, 20))
        style = self.style()
        for name, icon, page in [
            ("Kaynak Kod", QStyle.SP_FileIcon, self.code_view),
            ("Çağrı Grafiği", QStyle.SP_DriveNetIcon, self.graph_view),
            ("Metrikler", QStyle.SP_FileDialogDetailedView, self.metrics_view),
            ("RL Eğitimi", QStyle.SP_MediaPlay, self.training_view),
            ("Sonuçlar", QStyle.SP_DialogApplyButton,
             _placeholder("Cover rate, mutation score ve rapor ekranları (#16, #17, #24)")),
        ]:
            self.menu.addItem(QListWidgetItem(style.standardIcon(icon), name))
            self.stack.addWidget(page)
        self.menu.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.menu.setCurrentRow(0)

        open_button = QPushButton("Dosya Aç")
        open_button.clicked.connect(self.ask_open_file)

        left = QVBoxLayout()
        left.addWidget(open_button)
        left.addWidget(self.menu)

        body = QHBoxLayout()
        body.addLayout(left)
        body.addWidget(self.stack, stretch=1)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._header())
        content = QVBoxLayout()
        content.setContentsMargins(10, 10, 10, 10)
        content.addLayout(body)
        layout.addLayout(content, stretch=1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Hazır")

    def _header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        header.setStyleSheet(f"#header {{ background: {PRIMARY}; }} #header QLabel {{ color: white; }}")
        title = QLabel("RL ile Otomatik Test Üretimi")
        title.setStyleSheet("font-size: 17px; font-weight: bold;")
        self.file_label = QLabel("Dosya seçilmedi")

        row = QHBoxLayout(header)
        row.setContentsMargins(16, 10, 16, 10)
        row.addWidget(title)
        row.addStretch()
        row.addWidget(self.file_label)
        return header

    def ask_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Python dosyası seç", "", "Python (*.py)")
        if path:
            self.file_selected.emit(path)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if _dropped_py_file(event):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        path = _dropped_py_file(event)
        if path:
            self.file_selected.emit(path)

    def set_current_file(self, path: str) -> None:
        self.file_label.setText(Path(path).name)
        self.file_label.setToolTip(path)

    def show_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)

    def set_status(self, text: str) -> None:
        self.statusBar().showMessage(text)
