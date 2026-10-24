"""US2: Kod metrikleri ekranı."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QHeaderView, QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.views.widgets import GRADE_COLORS, card_row, section_title

SECTION_BACKGROUND = QColor("#eef4ff")

CARD_TITLES = {
    "loc": "Toplam satır",
    "block_count": "Fonksiyon / sınıf",
    "cc_avg": "Ortalama karmaşıklık",
    "mi": "Bakım kolaylığı (0–100)",
}


def _table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return table


def _grade_badge(grade: str) -> QWidget:
    badge = QLabel(grade)
    badge.setAlignment(Qt.AlignCenter)
    badge.setFixedSize(32, 22)
    badge.setStyleSheet(f"background: {GRADE_COLORS.get(grade, GRADE_COLORS['F']).name()};"
                        "border-radius: 4px; font-weight: bold;")
    cell = QWidget()
    layout = QHBoxLayout(cell)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(badge, alignment=Qt.AlignCenter)
    return cell


class MetricsView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        cards, self.cards = card_row(CARD_TITLES)
        self.metrics_table = _table(["Metrik", "Değer"])
        self.functions_table = _table(["Fonksiyon", "CC", "Derece"])

        left = QVBoxLayout()
        left.addWidget(section_title("Dosya metrikleri"))
        left.addWidget(self.metrics_table)
        right = QVBoxLayout()
        right.addWidget(section_title("Fonksiyon başına karmaşıklık"))
        right.addWidget(self.functions_table)

        tables = QHBoxLayout()
        tables.addLayout(left, stretch=3)
        tables.addLayout(right, stretch=2)

        layout = QVBoxLayout(self)
        layout.addLayout(cards)
        layout.addLayout(tables, stretch=1)

    def show_metrics(self, summary: dict[str, object], groups: list[tuple[str, list[tuple[str, object]]]],
                     functions: list[tuple[str, int, str]]) -> None:
        for key, card in self.cards.items():
            card.set_value(summary[key])

        rows = sum(len(items) + 1 for _, items in groups)
        self.metrics_table.setRowCount(rows)
        self.metrics_table.clearSpans()
        r = 0
        for group, items in groups:
            header = QTableWidgetItem(group)
            font = QFont()
            font.setBold(True)
            header.setFont(font)
            header.setBackground(SECTION_BACKGROUND)
            self.metrics_table.setItem(r, 0, header)
            self.metrics_table.setSpan(r, 0, 1, 2)
            r += 1
            for label, value in items:
                self.metrics_table.setItem(r, 0, QTableWidgetItem(label))
                self.metrics_table.setItem(r, 1, QTableWidgetItem(str(value)))
                r += 1

        self.functions_table.setRowCount(len(functions))
        for r, (name, cc, grade) in enumerate(functions):
            self.functions_table.setItem(r, 0, QTableWidgetItem(name))
            self.functions_table.setItem(r, 1, QTableWidgetItem(str(cc)))
            self.functions_table.setItem(r, 2, QTableWidgetItem(grade))
            # qt-material hücre arka planını ezdiği için derece, hücre içine rozet olarak çizilir.
            self.functions_table.setCellWidget(r, 2, _grade_badge(grade))

    def metric_rows(self) -> list[tuple[str, str]]:
        """Grup başlıkları hariç (etiket, değer) satırları; testler için."""
        t = self.metrics_table
        return [(t.item(r, 0).text(), t.item(r, 1).text()) for r in range(t.rowCount()) if t.item(r, 1)]
