import pytest
from PySide6.QtWidgets import QMessageBox

from app.controllers.analysis_controller import AnalysisController
from app.views.main_window import MainWindow


@pytest.fixture
def window(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.controller = AnalysisController(w)
    return w


def test_welcome_shown_before_file(window):
    assert window.code_view.pages.currentIndex() == 0
    assert window.file_label.text() == "Dosya seçilmedi"


def test_menu_switches_pages(window):
    assert window.menu.count() == window.stack.count() == 5
    window.menu.setCurrentRow(2)
    assert window.stack.currentWidget() is window.metrics_view


def test_open_file_fills_views(window, sample_path):
    window.file_selected.emit(str(sample_path))

    assert len(window.metrics_view.metric_rows()) >= 10
    names = [window.metrics_view.functions_table.item(r, 0).text()
             for r in range(window.metrics_view.functions_table.rowCount())]
    assert "fib" in names and "Stats.mean" in names
    assert window.metrics_view.cards["loc"].value_label.text() == "47"
    assert window.file_label.text() == "humaneval_sample.py"
    assert window.code_view.pages.currentWidget() is window.code_view.editor
    assert window.graph_view.cards["fonksiyon_sayisi"].value_label.text() == "8"
    assert window.graph_view.cards["ozyinelemeli"].value_label.text() == "1"


def test_external_checkbox_redraws(window, sample_path):
    window.file_selected.emit(str(sample_path))
    window.graph_view.external_check.setChecked(True)
    labels = {t.get_text() for t in window.graph_view.ax.texts}
    assert "print" in labels


def test_syntax_error_shows_message(window, tmp_path, monkeypatch):
    bad = tmp_path / "bozuk.py"
    bad.write_text("def f(:\n    pass\n", encoding="utf-8")
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: shown.append(args))

    window.file_selected.emit(str(bad))

    assert shown and "sözdizimi" in shown[0][2]
    assert window.metrics_view.metrics_table.rowCount() == 0
