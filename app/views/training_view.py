"""US3: RL eğitim ekranı (veri seti seçimi, ilerleme, ödül ve kapsam grafiği)."""
from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from app.views.widgets import MUTED, PRIMARY, card_row, section_title

CARD_TITLES = {
    "episodes": "Bölüm",
    "reward": "Ort. ödül (son 50)",
    "line": "Ort. satır kapsamı % (son 50)",
    "branch": "Ort. dal kapsamı % (son 50)",
}
WINDOW = 50  # hareketli ortalama penceresi


def moving_average(values: list[float], window: int = WINDOW) -> list[float]:
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= window:
            total -= values[i - window]
        out.append(total / min(i + 1, window))
    return out


def _recent_mean(values: list[float]) -> float | None:
    last = values[-WINDOW:]
    return sum(last) / len(last) if last else None


class TrainingView(QWidget):
    start_requested = Signal(str, int)  # veri seti, adım sayısı
    stop_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.dataset_box = QComboBox()
        self.steps_box = QSpinBox()
        self.steps_box.setRange(500, 500_000)
        self.steps_box.setSingleStep(1000)
        self.steps_box.setValue(5000)
        self.start_button = QPushButton("Eğitimi Başlat")
        self.start_button.clicked.connect(self._on_start)
        self.stop_button = QPushButton("Durdur")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_requested)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Veri seti:"))
        controls.addWidget(self.dataset_box)
        controls.addWidget(QLabel("Adım sayısı:"))
        controls.addWidget(self.steps_box)
        controls.addStretch()
        controls.addWidget(self.start_button)
        controls.addWidget(self.stop_button)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.message = QLabel("Veri seti seçip eğitimi başlatın.")
        self.message.setStyleSheet(f"color: {MUTED};")
        cards, self.cards = card_row(CARD_TITLES)

        self.figure = Figure(figsize=(6, 3.2), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self._reset_history()

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.progress)
        layout.addWidget(self.message)
        layout.addLayout(cards)
        layout.addWidget(section_title("Eğitim ilerlemesi"))
        layout.addWidget(self.canvas, stretch=1)

    def set_datasets(self, names: list[str]) -> None:
        self.dataset_box.clear()
        self.dataset_box.addItems(names)
        self.start_button.setEnabled(bool(names))
        if not names:
            self.message.setText("Veri seti yok: python scripts/prepare_datasets.py HumanEval")

    def _reset_history(self) -> None:
        self.rewards: list[float] = []
        self.lines: list[float] = []
        self.branches: list[float] = []

    def _on_start(self) -> None:
        if self.dataset_box.currentText():
            self.start_requested.emit(self.dataset_box.currentText(), self.steps_box.value())

    def set_running(self, running: bool) -> None:
        self.start_button.setEnabled(not running and self.dataset_box.count() > 0)
        self.stop_button.setEnabled(running)
        self.dataset_box.setEnabled(not running)
        self.steps_box.setEnabled(not running)
        if running:
            self._reset_history()
            self.progress.setValue(0)

    def add_episode(self, reward: float, line: float, branch: float, timesteps: int, total: int) -> None:
        """``branch`` < 0: bölümde dal yok."""
        self.rewards.append(reward)
        self.lines.append(line)
        if branch >= 0:
            self.branches.append(branch)
        self.progress.setValue(min(100, int(100 * timesteps / max(total, 1))))
        branch_mean = _recent_mean(self.branches)
        self.cards["episodes"].set_value(len(self.rewards))
        self.cards["reward"].set_value(f"{_recent_mean(self.rewards):+.3f}")
        self.cards["line"].set_value(f"{_recent_mean(self.lines):.1f}")
        self.cards["branch"].set_value("–" if branch_mean is None else f"{branch_mean:.1f}")
        self.message.setText(f"Eğitim sürüyor: {timesteps} / {total} adım")

    def redraw(self) -> None:
        self.figure.clear()
        top, bottom = self.figure.subplots(2, 1, sharex=True)
        x = range(1, len(self.rewards) + 1)
        top.plot(x, moving_average(self.rewards), color=PRIMARY)
        top.set_ylabel("Ödül")
        bottom.plot(x, moving_average(self.lines), color="#10b981")
        bottom.set_ylabel("Satır kapsamı %")
        bottom.set_xlabel("Bölüm")
        for ax in (top, bottom):
            ax.grid(alpha=0.3)
        self.canvas.draw_idle()

    def show_finished(self, text: str) -> None:
        self.message.setText(text)
        self.redraw()
