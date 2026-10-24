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


def test_menu_switches_pages(window):
    assert window.menu.count() == window.stack.count() == 5
    window.menu.setCurrentRow(2)
    assert window.stack.currentWidget() is window.metrics_view


def test_open_file_fills_views(window, sample_path):
    window.file_selected.emit(str(sample_path))

    assert window.metrics_view.metrics_table.rowCount() >= 10
    names = [window.metrics_view.functions_table.item(r, 0).text()
             for r in range(window.metrics_view.functions_table.rowCount())]
    assert "fib" in names and "Stats.mean" in names
    assert "humaneval_sample" in window.code_view.title.text()
    assert "Fonksiyon: 8" in window.graph_view.summary_label.text()
    assert "Özyinelemeli: 1" in window.graph_view.summary_label.text()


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
