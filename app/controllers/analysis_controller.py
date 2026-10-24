"""Dosya seçimi -> model hesapları -> ekran güncellemesi (US1, US2)."""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import QObject

from app.models.call_graph import build_call_graph, graph_summary
from app.models.data_loader import CodeSample, load_source_file
from app.models.metrics import METRIC_GROUPS, METRIC_LABELS, compute_metrics, per_function_complexity
from app.views.main_window import MainWindow

# Kişi A'nın Logger'ı (#12) gelene kadar standart logging
log = logging.getLogger(__name__)


class AnalysisController(QObject):
    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window
        self.sample: CodeSample | None = None
        window.file_selected.connect(self.open_file)
        window.graph_view.external_toggled.connect(self.refresh_graph)

    def open_file(self, path: str) -> None:
        start = time.perf_counter()
        try:
            sample = load_source_file(path)
            metrics = compute_metrics(sample.code)
            functions = per_function_complexity(sample.code)
        except SyntaxError as e:
            log.warning("Sözdizimi hatası: %s", e)
            self.window.show_error("Kod çözümlenemedi", f"Dosyada sözdizimi hatası var (satır {e.lineno}):\n{e.msg}")
            return
        except (OSError, UnicodeDecodeError) as e:
            log.warning("Dosya okunamadı: %s", e)
            self.window.show_error("Dosya okunamadı", str(e))
            return

        self.sample = sample
        values = metrics.as_dict()
        groups = [(group, [(METRIC_LABELS[k], values[k]) for k in keys]) for group, keys in METRIC_GROUPS.items()]
        self.window.set_current_file(path)
        self.window.code_view.show_source(sample.code)
        self.window.metrics_view.show_metrics(values, groups, functions)
        self.refresh_graph()

        elapsed = time.perf_counter() - start
        log.info("%s analiz edildi (%.2f sn)", path, elapsed)
        self.window.set_status(f"{sample.id}.py analiz edildi ({elapsed:.2f} sn)")

    def refresh_graph(self) -> None:
        if self.sample is None:
            return
        graph = build_call_graph(self.sample.code, include_external=self.window.graph_view.include_external())
        self.window.graph_view.show_graph(graph, graph_summary(graph))
