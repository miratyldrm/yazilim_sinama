"""US6: TestGenEval deney raporu ekranı (scripts/experiments.py çıktısını gösterir)."""
from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.models import experiment_report as report
from app.views.widgets import MUTED, PRIMARY, card_row, section_title

CARD_TITLES = {"samples": "Test örneği", "seeds": "Seed sayısı", "line": "Satır kapsamı % (RL)",
               "mutation": "Mutation score % (RL)"}
POLICY_LABELS = {"import": "Yalnızca import", "rastgele": "Rastgele (baseline)", "dqn": "RL (DQN)"}
POLICY_COLORS = {"import": "#d1d5db", "rastgele": "#9ca3af", "dqn": PRIMARY}
COLUMNS = [
    ("policy", "Politika"), ("compile_rate", "Derleme"), ("pass_rate", "Geçen %"),
    ("line_coverage", "Satır %"), ("branch_coverage", "Dal %"), ("mutation_score", "Mutation"),
    ("full_coverage", "Tam kapsam"), ("tests", "Test/örn."), ("steps", "Adım"),
]
FRACTION = {"compile_rate", "pass_rate"}  # 0-1 gelir, ekranda 0-100


def format_cell(row: dict, key: str) -> str:
    value = row.get(key)
    if key == "policy":
        return POLICY_LABELS.get(value, str(value))
    if value is None:
        return "–"
    text = f"{100 * value:.0f}" if key in FRACTION else f"{value:.1f}"
    std = row.get(f"{key}_std")
    return f"{text} ± {std:.2f}" if std and key not in FRACTION else text


class ExperimentView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.experiment_box = QComboBox()
        self.experiment_box.currentTextChanged.connect(self.show_experiment)
        refresh = QPushButton("Yenile")
        refresh.clicked.connect(self.refresh)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Deney:"))
        controls.addWidget(self.experiment_box)
        controls.addStretch()
        controls.addWidget(refresh)

        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setStyleSheet(f"color: {MUTED};")
        self.verdict = QLabel()
        self.verdict.setWordWrap(True)
        self.verdict.setStyleSheet("font-weight: bold;")
        cards, self.cards = card_row(CARD_TITLES)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([title for _, title in COLUMNS])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setMaximumHeight(130)

        self.figure = Figure(figsize=(6, 3), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.message)
        layout.addLayout(cards)
        layout.addWidget(self.verdict)
        layout.addWidget(section_title("Politika karşılaştırması (test örnekleri, seed ortalaması)"))
        layout.addWidget(self.table)
        layout.addWidget(self.canvas, stretch=1)

    def showEvent(self, event: QShowEvent) -> None:  # ekran her açıldığında yeni deney dosyaları görünsün
        super().showEvent(event)
        self.refresh()

    def refresh(self) -> None:
        current = self.experiment_box.currentText()
        names = report.list_experiments()
        self.experiment_box.blockSignals(True)
        self.experiment_box.clear()
        self.experiment_box.addItems(names)
        if current in names:
            self.experiment_box.setCurrentText(current)
        self.experiment_box.blockSignals(False)
        if names:
            self.show_experiment(self.experiment_box.currentText())
        else:
            self.clear("Deney sonucu yok: python scripts/experiments.py çalıştırın veya sonuç CSV'lerini "
                       "docs/results klasörüne koyun.")

    def clear(self, message: str) -> None:
        self.message.setText(message)
        self.verdict.setText("")
        self.table.setRowCount(0)
        self.figure.clear()
        self.canvas.draw_idle()
        for card in self.cards.values():
            card.set_value("–")

    def show_experiment(self, name: str) -> None:
        rows = report.load_summary(name) if name else []
        if not rows:
            return self.clear(f"{name} için özet bulunamadı.")
        usable = report.load_usable(name)
        if usable:
            self.message.setText(f"{name}: {usable.get('total')} örnekten {usable.get('usable')} tanesi "
                                 f"çalıştırılabilir, ölçüm {len(usable.get('test', []))} görülmemiş örnekte yapıldı.")
        else:
            self.message.setText(name)
        self.verdict.setText(report.verdict(rows))
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (key, _) in enumerate(COLUMNS):
                item = QTableWidgetItem(format_cell(row, key))
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(r, c, item)
        rl = next((row for row in rows if row["policy"] == "dqn"), rows[-1])
        self.cards["samples"].set_value(f"{rl.get('samples', '–'):.0f}" if rl.get("samples") else "–")
        self.cards["seeds"].set_value(f"{rl.get('seeds', '–'):.0f}" if rl.get("seeds") else "–")
        self.cards["line"].set_value(format_cell(rl, "line_coverage"))
        self.cards["mutation"].set_value(format_cell(rl, "mutation_score"))
        self._draw(rows)

    def _draw(self, rows: list[dict]) -> None:
        self.figure.clear()
        ax = self.figure.subplots()
        metrics = [("line_coverage", "Satır kapsamı"), ("branch_coverage", "Dal kapsamı"),
                   ("mutation_score", "Mutation score")]
        width = 0.8 / len(rows)
        for i, row in enumerate(rows):
            values = [row.get(key) or 0.0 for key, _ in metrics]
            errors = [row.get(f"{key}_std") or 0.0 for key, _ in metrics]
            bars = ax.bar([x + i * width for x in range(len(metrics))], values, width, yerr=errors, capsize=3,
                          label=POLICY_LABELS.get(row["policy"], row["policy"]),
                          color=POLICY_COLORS.get(row["policy"], "#10b981"))
            ax.bar_label(bars, fmt="%.1f", fontsize=8, padding=2)
        ax.set_xticks([x + width * (len(rows) - 1) / 2 for x in range(len(metrics))], [n for _, n in metrics])
        ax.set_ylim(0, 105)
        ax.set_ylabel("%")
        ax.legend()
        ax.grid(axis="y", alpha=0.3)
        self.canvas.draw_idle()
