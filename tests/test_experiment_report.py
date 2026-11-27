"""US6 deney raporu: CSV okuyucu ve ekran (#24)."""
from __future__ import annotations

import json

from app.models import experiment_report as report
from app.views.experiment_view import format_cell
from app.views.main_window import MainWindow

SUMMARY = (
    "policy,samples,seeds,compile_rate,line_coverage,line_coverage_std,branch_coverage,mutation_score,tests\n"
    "import,73,1,1.0,23.9,,0.6,,0.0\n"
    "dqn,73,3,1.0,32.0,0.30,10.0,4.3,3.2\n"
    "rastgele,73,3,1.0,32.0,0.08,10.2,4.3,3.4\n"
)
RUNS = ("policy,seed,id,repo,line_coverage\n"
        "dqn,0,a,sympy,30\ndqn,1,b,sympy,40\nrastgele,0,a,sympy,20\nrastgele,0,c,django,50\n")


def make_dir(tmp_path):
    (tmp_path / "TestGenEval_summary.csv").write_text(SUMMARY, encoding="utf-8")
    (tmp_path / "TestGenEval_runs.csv").write_text(RUNS, encoding="utf-8")
    (tmp_path / "usable_TestGenEval.json").write_text(
        json.dumps({"total": 1420, "usable": 101, "test": ["a", "b"]}), encoding="utf-8")
    return [tmp_path]


def test_ozet_sirali_okunur(tmp_path):
    dirs = make_dir(tmp_path)
    assert report.list_experiments(dirs) == ["TestGenEval"]
    rows = report.load_summary("TestGenEval", dirs)
    assert [r["policy"] for r in rows] == ["import", "rastgele", "dqn"]
    assert rows[0]["mutation_score"] is None and rows[2]["line_coverage"] == 32.0


def test_depo_ortalamasi(tmp_path):
    by_repo = report.repo_breakdown("TestGenEval", dirs=make_dir(tmp_path))
    assert by_repo["sympy"] == {"dqn": 35.0, "rastgele": 20.0}
    assert by_repo["django"] == {"rastgele": 50.0}


def test_hukum_fark_gurultu_icindeyse_anlamli_degil(tmp_path):
    rows = report.load_summary("TestGenEval", make_dir(tmp_path))
    assert "anlamlı fark yok" in report.verdict(rows)
    rows[2]["line_coverage"] = 40.0
    assert "RL daha iyi" in report.verdict(rows)
    assert "yeterli veri yok" in report.verdict([])


def test_bos_klasor(tmp_path):
    assert report.list_experiments([tmp_path]) == []
    assert report.load_summary("x", [tmp_path]) == [] and report.load_usable("x", [tmp_path]) == {}


def test_format_cell():
    row = {"policy": "dqn", "pass_rate": 1.0, "line_coverage": 32.04, "line_coverage_std": 0.3, "mutation_score": None}
    assert format_cell(row, "policy") == "RL (DQN)"
    assert format_cell(row, "pass_rate") == "100"
    assert format_cell(row, "line_coverage") == "32.0 ± 0.30"
    assert format_cell(row, "mutation_score") == "–"


def test_ekran_ozeti_gosterir(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(report, "search_dirs", lambda: make_dir(tmp_path))
    window = MainWindow()
    qtbot.addWidget(window)
    view = window.experiment_view
    view.refresh()
    assert view.table.rowCount() == 3
    assert view.table.item(2, 0).text() == "RL (DQN)"
    assert view.cards["seeds"].value_label.text() == "3"
    assert "101" in view.message.text()


def test_ekran_veri_yokken_aciklama_verir(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(report, "search_dirs", lambda: [tmp_path])
    window = MainWindow()
    qtbot.addWidget(window)
    window.experiment_view.refresh()
    assert window.experiment_view.table.rowCount() == 0
    assert "Deney sonucu yok" in window.experiment_view.message.text()
