"""US1: Çağrı grafiği ekranı."""
from __future__ import annotations

import networkx as nx
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.utils.graph_plot import draw_call_graph

SUMMARY_LABELS = {
    "fonksiyon_sayisi": "Fonksiyon",
    "cagri_sayisi": "Çağrı",
    "ozyinelemeli": "Özyinelemeli",
    "kok_fonksiyon": "Kök fonksiyon",
}


class GraphView(QWidget):
    external_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.figure = Figure(tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.ax = self.figure.add_subplot()
        self.ax.set_axis_off()

        self.external_check = QCheckBox("Harici çağrıları göster (print, len vb.)")
        self.external_check.toggled.connect(self.external_toggled)
        self.summary_label = QLabel()

        top = QHBoxLayout()
        top.addWidget(self.external_check)
        top.addStretch()
        top.addWidget(self.summary_label)

        legend = QLabel("Mavi: fonksiyon · Kırmızı: özyinelemeli · Gri kare: harici çağrı")

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.canvas, stretch=1)
        layout.addWidget(legend)

    def include_external(self) -> bool:
        return self.external_check.isChecked()

    def show_graph(self, graph: nx.DiGraph, summary: dict[str, int]) -> None:
        draw_call_graph(graph, self.ax)
        self.canvas.draw_idle()
        self.summary_label.setText("   ".join(f"{SUMMARY_LABELS[k]}: {v}" for k, v in summary.items()))
