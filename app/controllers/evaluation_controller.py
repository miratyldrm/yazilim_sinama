"""Eğitilmiş ajan ile rastgele üretimi aynı örneklerde ölçer ve karşılaştırır (#16, #17, #21).

Veri setlerinin yanında, bir dosya açıldıysa o dosya ve dosyanın ait olduğu proje de seçilebilir."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from app.core.config import ConfigManager
from app.core.logger import get_logger
from app.models.data_loader import (
    CodeSample, available_datasets, import_root, load_dataset, load_project, load_source_file,
)
from app.views.main_window import MainWindow

log = get_logger(__name__)


def list_models() -> list[str]:
    models_dir = ConfigManager().path("paths.models_dir")
    return sorted(p.name for p in models_dir.glob("*.zip")) if models_dir.is_dir() else []


class EvaluationWorker(QThread):
    progress = Signal(int, int, str)  # biten, toplam, açıklama
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, model_file: str, dataset: str, limit: int, mutation: bool,
                 parent: QObject | None = None, samples: list[CodeSample] | None = None) -> None:
        """``samples`` verilirse ``dataset`` yerine bu örnekler (açık dosya veya proje) kullanılır."""
        super().__init__(parent)
        self.model_file, self.dataset, self.limit, self.mutation = model_file, dataset, limit, mutation
        self.samples = samples

    def run(self) -> None:
        try:
            from app.models.rl.agent import (
                as_policy, generate_for_dataset, load_agent, usable_samples, uses_branch_features,
            )
            from app.models.rl.env import TestGenEnv
            from app.models.test_runner import TestRunner, aggregate

            cfg = ConfigManager()
            seed = cfg.get("rl.seed")
            samples = (self.samples[:self.limit] if self.samples is not None
                       else load_dataset(self.dataset, limit=self.limit))
            model_path = Path(cfg.path("paths.models_dir")) / self.model_file
            model = load_agent(model_path)
            policies = [("dqn", as_policy(model)), ("rastgele", None)]
            runner = TestRunner(mutation=self.mutation)
            # ortamin gozlemi modelinkiyle ayni olmali (dal ozellikleriyle egitilmis modeller)
            env = TestGenEnv(samples, seed=seed, branch_features=uses_branch_features(model))
            summaries = {}
            try:
                # ilerleme çubuğu yalnızca test üretilebilen örnekleri saysın
                samples = usable_samples(env, samples)
                if not samples:
                    raise ValueError("Test üretilebilecek örnek yok (çağrılabilir fonksiyon bulunamadı "
                                     "ya da modül yüklenemedi): " + "; ".join(
                                         f"{k}: {v}" for k, v in list(env.unusable.items())[:3]))
                total = len(samples) * len(policies)
                for index, (label, policy) in enumerate(policies):
                    def on_result(g, index=index, label=label, counter=[0]) -> None:
                        counter[0] += 1
                        self.progress.emit(index * len(samples) + counter[0], total, f"{label}: {g.sample_id}")

                    results = generate_for_dataset(env, samples, policy, seed, runner, on_result=on_result)
                    summary = aggregate([g.run for g in results])
                    summary["tests"] = sum(g.run.total for g in results) / len(results) if results else None
                    summaries[label] = summary
            finally:
                env.close()
            self.done.emit(summaries)
        except Exception as e:  # noqa: BLE001  (hata arayüzde gösterilir, uygulama çökmez)
            log.exception("Karşılaştırma başarısız")
            self.failed.emit(str(e))


class EvaluationController(QObject):
    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.view = window.results_view
        self.worker: EvaluationWorker | None = None
        self.file: Path | None = None
        self.refresh_options()
        self.view.evaluate_requested.connect(self.start)
        window.file_selected.connect(self._file_selected)
        # eğitim bitince yeni model listede görünsün
        window.menu.currentRowChanged.connect(lambda _: self.refresh_options() if not self.worker else None)

    def _file_selected(self, path: str) -> None:
        self.file = Path(path).resolve()
        if not self.worker:
            self.refresh_options()

    def file_options(self) -> list[str]:
        if self.file is None:
            return []
        return [f"Açık dosya: {self.file.name}", f"Dosyanın projesi: {import_root(self.file).name}"]

    def refresh_options(self) -> None:
        current = self.view.model_box.currentText(), self.view.dataset_box.currentText()
        self.view.set_options(list_models(), available_datasets() + self.file_options())
        for box, text in zip((self.view.model_box, self.view.dataset_box), current):
            index = box.findText(text)
            if index >= 0:
                box.setCurrentIndex(index)

    def _samples(self, option: str) -> list[CodeSample] | None:
        """Açık dosya veya proje seçeneğinin örnekleri; veri seti seçildiyse None."""
        options = self.file_options()
        if option not in options:
            return None
        if option == options[0]:
            return [load_source_file(self.file)]
        return load_project(import_root(self.file))

    def start(self, model_file: str, limit: int, mutation: bool) -> None:
        dataset = self.view.dataset_box.currentText()
        self.view.set_running(True)
        self.view.message.setText("Model yükleniyor...")
        try:
            samples = self._samples(dataset)
        except (OSError, UnicodeDecodeError) as e:
            self._failed(str(e))
            return
        self.worker = EvaluationWorker(model_file, dataset, limit, mutation, self, samples)
        self.worker.progress.connect(lambda done, total, text: self.view.set_progress(done, total, text))
        self.worker.done.connect(self._finished)
        self.worker.failed.connect(self._failed)
        self.worker.start()
        self.window.set_status(f"Karşılaştırma başladı ({dataset}, {limit} örnek)")

    def _finished(self, summaries: dict) -> None:
        self.worker = None
        self.view.set_running(False)
        self.view.show_results(summaries)
        self.view.message.setText("Karşılaştırma tamamlandı.")
        self.window.set_status("Karşılaştırma tamamlandı")

    def _failed(self, error: str) -> None:
        self.worker = None
        self.view.set_running(False)
        self.view.message.setText("Karşılaştırma başarısız oldu.")
        self.window.show_error("Karşılaştırma başarısız", error)
