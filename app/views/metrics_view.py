"""US2: Kod metrikleri ekranı."""
from __future__ import annotations

from PySide6.QtWidgets import QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget


def _table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return table


def _fill(table: QTableWidget, rows: list[tuple]) -> None:
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            table.setItem(r, c, QTableWidgetItem(str(value)))


class MetricsView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.metrics_table = _table(["Metrik", "Değer"])
        self.functions_table = _table(["Fonksiyon", "CC", "Derece"])

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Dosya metrikleri"))
        layout.addWidget(self.metrics_table, stretch=3)
        layout.addWidget(QLabel("Fonksiyon başına cyclomatic complexity (A en iyi, F en kötü)"))
        layout.addWidget(self.functions_table, stretch=2)

    def show_metrics(self, metrics: list[tuple[str, float]], functions: list[tuple[str, int, str]]) -> None:
        _fill(self.metrics_table, metrics)
        _fill(self.functions_table, functions)
