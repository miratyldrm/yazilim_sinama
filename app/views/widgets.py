"""Ekranlarda ortak kullanılan küçük bileşenler."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

PRIMARY = "#2979ff"  # qt-material light_blue ana rengi
MUTED = "#6b7280"

# radon CC derecesi -> hücre arka planı (A/B iyi, C/D orta, E/F kötü)
GRADE_COLORS = {
    "A": QColor("#a7f3d0"), "B": QColor("#a7f3d0"),
    "C": QColor("#fde68a"), "D": QColor("#fde68a"),
    "E": QColor("#fecaca"), "F": QColor("#fecaca"),
}


class StatCard(QFrame):
    """Büyük bir sayı ve altında kısa açıklama gösteren kart."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setStyleSheet(
            "#statCard { background: white; border: 1px solid #e5e7eb; border-radius: 8px; }")
        self.value_label = QLabel("–")
        self.value_label.setStyleSheet(f"font-size: 22px; font-weight: bold; color: {PRIMARY};")
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet(f"color: {MUTED};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.addWidget(self.value_label)
        layout.addWidget(self.title_label)

    def set_value(self, value: object) -> None:
        self.value_label.setText(str(value))


def card_row(titles: dict[str, str]) -> tuple[QHBoxLayout, dict[str, StatCard]]:
    """Anahtar -> başlık sözlüğünden yan yana kart satırı üretir."""
    row = QHBoxLayout()
    cards = {key: StatCard(title) for key, title in titles.items()}
    for card in cards.values():
        row.addWidget(card)
    return row, cards


def section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-size: 14px; font-weight: bold; margin-top: 6px;")
    label.setAlignment(Qt.AlignLeft)
    return label
