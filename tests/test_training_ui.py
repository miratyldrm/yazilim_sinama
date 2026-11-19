"""RL eğitim ekranı ve arka plan iş parçacığı (#19)."""
from __future__ import annotations

import pytest

from app.controllers.training_controller import TrainingController
from app.views.main_window import MainWindow
from app.views.training_view import moving_average


def test_moving_average_pencereyi_kaydirir():
    assert moving_average([1, 2, 3, 4], window=2) == [1, 1.5, 2.5, 3.5]


def test_view_bolum_ekler_ve_kartlari_gunceller(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    view = window.training_view
    view.add_episode(0.5, 40.0, -1.0, 100, 1000)
    view.add_episode(1.5, 60.0, 50.0, 200, 1000)
    assert view.cards["episodes"].value_label.text() == "2"
    assert view.cards["reward"].value_label.text() == "+1.000"
    assert view.cards["line"].value_label.text() == "50.0"
    assert view.cards["branch"].value_label.text() == "50.0"
    assert view.progress.value() == 20


def test_veri_seti_yoksa_baslat_kapali(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    window.training_view.set_datasets([])
    assert not window.training_view.start_button.isEnabled()


@pytest.mark.timeout(240)
def test_egitim_arayuzu_dondurmadan_calisir(qtbot, tmp_path, monkeypatch, request):
    from app.core.config import ConfigManager
    from app.models.data_loader import CodeSample

    sample = CodeSample(id="t/f", dataset="t", code="def f(n):\n    if n > 1:\n        return n\n    return 0\n",
                        tests=None, entry_point="f", split="all", module_name="f", standalone=True, meta={})
    monkeypatch.setattr("app.controllers.training_controller.load_dataset", lambda name: [sample])
    monkeypatch.setattr("app.controllers.training_controller.available_datasets", lambda: ["t"])
    cfg = ConfigManager()
    old = cfg.get("paths.models_dir")
    cfg.set("paths.models_dir", str(tmp_path))
    request.addfinalizer(lambda: cfg.set("paths.models_dir", old))

    window = MainWindow()
    qtbot.addWidget(window)
    controller = TrainingController(window)
    controller.start("t", 500)
    assert not window.training_view.start_button.isEnabled()
    qtbot.waitUntil(window.training_view.start_button.isEnabled, timeout=200_000)
    assert window.training_view.rewards
    assert "tamamlandı" in window.training_view.message.text()
