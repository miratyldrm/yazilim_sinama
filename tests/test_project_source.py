"""Açık dosya ve proje: kendi importları olan dosyalarda RL ile test üretimi."""
from __future__ import annotations

import pytest

from app.controllers.evaluation_controller import EvaluationController
from app.models.data_loader import import_root, load_project, load_source_file, project_files
from app.models.rl.agent import generate_tests
from app.models.rl.env import TestGenEnv
from app.models.test_runner import TestRunner
from app.views.main_window import MainWindow

# proje/settings.py + proje/pkg/shapes.py; shapes kendi projesinden import ediyor
SETTINGS = "LIMIT = 10\n"
SHAPES = '''import settings
from pkg.util import double


def clamp(n: int):
    if n > settings.LIMIT:
        return settings.LIMIT
    return double(n)
'''
UTIL = "def double(n):\n    return 2 * n\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proje"
    (root / "pkg").mkdir(parents=True)
    (root / "settings.py").write_text(SETTINGS, encoding="utf-8")
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "shapes.py").write_text(SHAPES, encoding="utf-8")
    (root / "pkg" / "util.py").write_text(UTIL, encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_shapes.py").write_text("", encoding="utf-8")
    (root / ".venv").mkdir()
    (root / ".venv" / "x.py").write_text("", encoding="utf-8")
    return root


def test_import_root_ve_modul_adi(project):
    assert import_root(project / "pkg" / "shapes.py") == project.resolve()
    assert import_root(project / "settings.py") == project.resolve()
    sample = load_source_file(project / "pkg" / "shapes.py")
    assert sample.module_name == "pkg.shapes" and sample.id == "pkg.shapes"
    assert sample.meta["paths"] == [str(project.resolve())]


def test_proje_dosyalari_testleri_ve_sanal_ortami_atlar(project):
    names = [p.relative_to(project.resolve()).as_posix() for p in project_files(project)]
    assert names == ["pkg/__init__.py", "pkg/shapes.py", "pkg/util.py", "settings.py"]
    assert [s.id for s in load_project(project)] == ["pkg.__init__", "pkg.shapes", "pkg.util", "settings"]


@pytest.mark.timeout(120)
def test_kendi_importlari_olan_dosyada_test_uretilir(project):
    sample = load_source_file(project / "pkg" / "shapes.py")
    env = TestGenEnv([sample], seed=0, max_steps=10)
    try:
        g = generate_tests(env, sample, None, 0, TestRunner(mutation=False))
    finally:
        env.close()
    assert "from pkg_shapes import clamp" in g.tests_code
    assert g.run.compiled and g.run.failed == 0 and g.run.errors == 0 and g.run.total > 0
    assert g.run.line_coverage == 100.0


def test_import_yolu_olmadan_yuklenemez(project):
    # kontrol: proje kökü verilmezse ``import settings`` bulunamaz
    sample = load_source_file(project / "pkg" / "shapes.py")
    sample.meta["paths"] = []
    env = TestGenEnv([sample], seed=0)
    try:
        with pytest.raises(ValueError):
            env.reset(options={"sample": sample})
        assert "ModuleNotFoundError" in env.unusable[sample.id]
    finally:
        env.close()


def test_sonuclar_ekrani_acik_dosya_ve_proje_secenekleri(qtbot, project):
    window = MainWindow()
    qtbot.addWidget(window)
    controller = EvaluationController(window)
    assert controller.file_options() == []
    window.file_selected.emit(str(project / "pkg" / "shapes.py"))
    box = window.results_view.dataset_box
    items = [box.itemText(i) for i in range(box.count())]
    assert items[-2:] == ["Açık dosya: shapes.py", "Dosyanın projesi: proje"]
    assert [s.id for s in controller._samples(items[-2])] == ["pkg.shapes"]
    assert len(controller._samples(items[-1])) == 4
    assert controller._samples("HumanEval") is None
