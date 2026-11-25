"""Sonuçlar ekranı: RL ve rastgele karşılaştırması (#16, #17, #21)."""
from __future__ import annotations

import pytest

from app.controllers.evaluation_controller import EvaluationController
from app.views.main_window import MainWindow
from app.views.results_view import format_value

SUMMARY = {"runs": 3, "compile_rate": 1.0, "pass_rate": 1.0, "line_coverage": 80.0,
           "branch_coverage": None, "mutation_score": 50.0, "duration": 1.2, "tests": 2.5}


def test_format_value():
    assert format_value("compile_rate", 1.0) == "100"
    assert format_value("line_coverage", 33.333) == "33.3"
    assert format_value("branch_coverage", None) == "–"
    assert format_value("label", "dqn") == "RL (DQN)"


def test_sonuclar_tablo_ve_kartlari_doldurur(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    view = window.results_view
    view.show_results({"dqn": SUMMARY, "rastgele": SUMMARY | {"line_coverage": 70.0}})
    assert view.table.rowCount() == 2
    assert view.table.item(0, 0).text() == "RL (DQN)"
    assert view.table.item(1, 4).text() == "70.0"
    assert view.cards["line"].value_label.text() == "80.0"
    assert view.cards["branch"].value_label.text() == "–"


def test_model_yoksa_karsilastir_kapali(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.results_view.set_options([], ["HumanEval"])
    assert not window.results_view.run_button.isEnabled()


@pytest.mark.timeout(300)
def test_karsilastirma_arka_planda_calisir(qtbot, tmp_path, monkeypatch, request):
    from app.core.config import ConfigManager
    from app.models.data_loader import CodeSample
    from app.models.rl.agent import train_dqn

    sample = CodeSample(id="t/f", dataset="t", code="def f(n):\n    if n > 1:\n        return n\n    return 0\n",
                        entry_point="f", module_name="f")
    cfg = ConfigManager()
    old = cfg.get("paths.models_dir")
    cfg.set("paths.models_dir", str(tmp_path))
    request.addfinalizer(lambda: cfg.set("paths.models_dir", old))
    train_dqn([sample], 300, save_path=tmp_path / "dqn_t")
    monkeypatch.setattr("app.controllers.evaluation_controller.load_dataset", lambda name, limit=None: [sample])
    monkeypatch.setattr("app.controllers.evaluation_controller.available_datasets", lambda: ["t"])

    window = MainWindow()
    qtbot.addWidget(window)
    controller = EvaluationController(window)
    assert window.results_view.model_box.currentText() == "dqn_t.zip"
    controller.start("dqn_t.zip", 1, False)
    assert not window.results_view.run_button.isEnabled()
    qtbot.waitUntil(window.results_view.run_button.isEnabled, timeout=250_000)
    assert window.results_view.table.rowCount() == 2
    assert "tamamlandı" in window.results_view.message.text()
