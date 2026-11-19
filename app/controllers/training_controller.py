"""RL eğitimini arayüzü dondurmadan arka planda çalıştırır (#19)."""
from __future__ import annotations

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from app.core.config import ConfigManager
from app.core.logger import get_logger
from app.models.data_loader import available_datasets, load_dataset
from app.views.main_window import MainWindow

log = get_logger(__name__)


class TrainingWorker(QThread):
    episode = Signal(float, float, float, int)  # ödül, satır %, dal % (yoksa -1), o ana kadarki adım
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, dataset: str, timesteps: int, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.dataset = dataset
        self.timesteps = timesteps
        self._stop = False

    def request_stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            # torch ve stable-baselines3 yalnızca eğitim başlayınca yüklenir
            from app.models.rl.agent import train_dqn

            cfg = ConfigManager()
            samples = load_dataset(self.dataset)
            steps = 0

            def on_episode(ep) -> None:
                nonlocal steps
                steps += ep.steps
                branch = -1.0 if ep.branch_coverage is None else ep.branch_coverage
                self.episode.emit(ep.reward, ep.line_coverage, branch, steps)

            result = train_dqn(samples, self.timesteps, on_episode=on_episode,
                               save_path=cfg.path("paths.models_dir") / f"dqn_{self.dataset}",
                               should_stop=lambda: self._stop)
            state = "durduruldu" if self._stop else "tamamlandı"
            self.done.emit(f"Eğitim {state}: {result.timesteps} adım, {len(result.history)} bölüm, "
                           f"{result.duration:.0f} sn. Model: {result.path}")
        except Exception as e:  # noqa: BLE001  (hata arayüzde gösterilir, uygulama çökmez)
            log.exception("RL eğitimi başarısız")
            self.failed.emit(str(e))


class TrainingController(QObject):
    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.view = window.training_view
        self.worker: TrainingWorker | None = None
        self.view.set_datasets(available_datasets())
        self.view.start_requested.connect(self.start)
        self.view.stop_requested.connect(self.stop)
        # grafik her bölümde değil, yarım saniyede bir yenilenir
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.view.redraw)

    def start(self, dataset: str, timesteps: int) -> None:
        self.view.set_running(True)
        self.view.message.setText("Model yükleniyor...")
        self.worker = TrainingWorker(dataset, timesteps, self)
        self.worker.episode.connect(
            lambda reward, line, branch, steps: self.view.add_episode(reward, line, branch, steps, timesteps))
        self.worker.done.connect(self._finished)
        self.worker.failed.connect(self._failed)
        self.worker.start()
        self.timer.start()
        self.window.set_status(f"RL eğitimi başladı ({dataset})")

    def stop(self) -> None:
        if self.worker:
            self.worker.request_stop()
            self.view.stop_button.setEnabled(False)
            self.view.message.setText("Durduruluyor...")

    def _finish_ui(self) -> None:
        self.timer.stop()
        self.view.set_running(False)

    def _finished(self, text: str) -> None:
        self._finish_ui()
        self.view.show_finished(text)
        self.window.set_status(text)

    def _failed(self, error: str) -> None:
        self._finish_ui()
        self.view.show_finished("Eğitim başarısız oldu.")
        self.window.show_error("RL eğitimi başarısız", error)
