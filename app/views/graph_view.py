"""US1: Çağrı grafiği ekranı."""
from __future__ import annotations

import networkx as nx
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.utils.graph_plot import EXTERNAL_COLOR, INTERNAL_COLOR, RECURSIVE_COLOR, draw_call_graph
from app.views.widgets import MUTED, card_row

SUMMARY_LABELS = {
    "fonksiyon_sayisi": "Fonksiyon",
    "cagri_sayisi": "Çağrı",
    "ozyinelemeli": "Özyinelemeli",
    "kok_fonksiyon": "Kök fonksiyon",
}


def _legend() -> QHBoxLayout:
    row = QHBoxLayout()
    for color, text, radius in [(INTERNAL_COLOR, "Fonksiyon", 6), (RECURSIVE_COLOR, "Özyinelemeli", 6),
                                (EXTERNAL_COLOR, "Harici çağrı", 1)]:
        dot = QLabel()
        dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background: {color}; border-radius: {radius}px;")
        label = QLabel(text)
        label.setStyleSheet(f"color: {MUTED}; margin-right: 12px;")
        row.addWidget(dot)
        row.addWidget(label)
    row.addStretch()
    return row


class GraphView(QWidget):
    external_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        cards, self.cards = card_row(SUMMARY_LABELS)

        self.figure = Figure(tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.ax = self.figure.add_subplot()
        self.ax.set_axis_off()
        frame = QFrame()
        frame.setStyleSheet("QFrame { background: white; border: 1px solid #e5e7eb; border-radius: 8px; }")
        QVBoxLayout(frame).addWidget(self.canvas)

        self.external_check = QCheckBox("Harici çağrıları göster (print, len vb.)")
        self.external_check.toggled.connect(self.external_toggled)

        bottom = _legend()
        bottom.addWidget(self.external_check)

        layout = QVBoxLayout(self)
        layout.addLayout(cards)
        layout.addWidget(frame, stretch=1)
        layout.addLayout(bottom)

    def include_external(self) -> bool:
        return self.external_check.isChecked()

    def show_graph(self, graph: nx.DiGraph, summary: dict[str, int]) -> None:
        draw_call_graph(graph, self.ax)
        self.canvas.draw_idle()
        for key, value in summary.items():
            self.cards[key].set_value(value)
