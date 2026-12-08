"""US4, US5, baseline: RL ajanı ile rastgele üretimin karşılaştırma ekranı."""
from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.views.widgets import MUTED, PRIMARY, card_row, section_title

CARD_TITLES = {
    "line": "Satır kapsamı % (RL)",
    "branch": "Dal kapsamı % (RL)",
    "tests": "Örnek başına test (RL)",
    "mutation": "Mutation score % (RL)",
}
COLUMNS = [
    ("label", "Politika"), ("runs", "Örnek"), ("compile_rate", "Derleme"), ("pass_rate", "Geçen %"),
    ("line_coverage", "Satır %"), ("branch_coverage", "Dal %"), ("mutation_score", "Mutation"),
    ("tests", "Test/örn."), ("duration", "Süre (sn)"),
]
PERCENT = {"compile_rate", "pass_rate"}  # 0-1 olarak gelir, ekranda 0-100
LABELS = {"dqn": "RL (DQN)", "rastgele": "Rastgele (baseline)"}


def format_value(key: str, value: object) -> str:
    if value is None:
        return "–"
    if key == "label":
        return LABELS.get(str(value), str(value))
    if key == "runs":
        return str(value)
    return f"{100 * value:.0f}" if key in PERCENT else f"{value:.1f}"


class ResultsView(QWidget):
    evaluate_requested = Signal(str, int, bool)  # model dosyası, örnek sayısı, mutation

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.model_box = QComboBox()
        self.dataset_box = QComboBox()
        self.limit_box = QSpinBox()
        self.limit_box.setRange(1, 1000)
        self.limit_box.setValue(20)
        self.mutation_box = QCheckBox("Mutation score da ölç (yavaş)")
        self.run_button = QPushButton("Karşılaştır")
        self.run_button.clicked.connect(self._on_run)

        controls = QHBoxLayout()
        for text, widget in [("Model:", self.model_box), ("Veri seti:", self.dataset_box),
                             ("Örnek sayısı:", self.limit_box)]:
            controls.addWidget(QLabel(text))
            controls.addWidget(widget)
        controls.addWidget(self.mutation_box)
        controls.addStretch()
        controls.addWidget(self.run_button)

        self.progress = QProgressBar()
        self.message = QLabel("Eğitilmiş bir model ve veri seti seçip karşılaştırmayı başlatın.")
        self.message.setStyleSheet(f"color: {MUTED};")
        cards, self.cards = card_row(CARD_TITLES)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels([title for _, title in COLUMNS])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setMaximumHeight(110)

        self.figure = Figure(figsize=(6, 3), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.progress)
        layout.addWidget(self.message)
        layout.addLayout(cards)
        layout.addWidget(section_title("RL ve rastgele üretim karşılaştırması"))
        layout.addWidget(self.table)
        layout.addWidget(self.canvas, stretch=1)

    def set_options(self, models: list[str], datasets: list[str]) -> None:
        self.model_box.clear()
        self.model_box.addItems(models)
        self.dataset_box.clear()
        self.dataset_box.addItems(datasets)
        ready = bool(models and datasets)
        self.run_button.setEnabled(ready)
        if not models:
            self.message.setText("Eğitilmiş model yok: önce 'RL Eğitimi' ekranından bir eğitim yapın.")
        elif not datasets:
            self.message.setText("Veri seti yok: python scripts/prepare_datasets.py HumanEval")

    def _on_run(self) -> None:
        self.evaluate_requested.emit(self.model_box.currentText(), self.limit_box.value(),
                                     self.mutation_box.isChecked())

    def set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running and self.model_box.count() > 0 and self.dataset_box.count() > 0)
        if running:
            self.progress.setValue(0)
            self.table.setRowCount(0)

    def set_progress(self, done: int, total: int, text: str) -> None:
        self.progress.setValue(int(100 * done / max(total, 1)))
        self.message.setText(text)

    def show_results(self, summaries: dict[str, dict]) -> None:
        """``summaries``: politika adı -> ``aggregate`` sözlüğü + ``tests`` (örnek başına test)."""
        self.table.setRowCount(len(summaries))
        for row, (label, summary) in enumerate(summaries.items()):
            for col, (key, _) in enumerate(COLUMNS):
                value = label if key == "label" else summary.get(key)
                item = QTableWidgetItem(format_value(key, value))
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)
        rl = summaries.get("dqn")
        if rl:
            self.cards["line"].set_value(format_value("line_coverage", rl.get("line_coverage")))
            self.cards["branch"].set_value(format_value("branch_coverage", rl.get("branch_coverage")))
            self.cards["tests"].set_value(format_value("tests", rl.get("tests")))
            self.cards["mutation"].set_value(format_value("mutation_score", rl.get("mutation_score")))
        self._draw(summaries)

    def _draw(self, summaries: dict[str, dict]) -> None:
        self.figure.clear()
        ax = self.figure.subplots()
        metrics = [("line_coverage", "Satır"), ("branch_coverage", "Dal"), ("mutation_score", "Mutation")]
        width = 0.8 / max(len(summaries), 1)
        colors = [PRIMARY, "#9ca3af", "#10b981"]
        for i, (label, summary) in enumerate(summaries.items()):
            values = [summary.get(key) or 0.0 for key, _ in metrics]
            positions = [x + i * width for x in range(len(metrics))]
            bars = ax.bar(positions, values, width, label=LABELS.get(label, label), color=colors[i % 3])
            ax.bar_label(bars, fmt="%.1f", fontsize=8)
        ax.set_xticks([x + width * (len(summaries) - 1) / 2 for x in range(len(metrics))],
                      [name for _, name in metrics])
        ax.set_ylim(0, 105)
        ax.set_ylabel("%")
        ax.legend()
        ax.grid(axis="y", alpha=0.3)
        self.canvas.draw_idle()
