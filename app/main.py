"""Uygulamanın giriş noktası: python -m app.main"""
from __future__ import annotations

import multiprocessing
import sys


def _frozen_entry() -> None:
    """PyInstaller .exe için iki ön hazırlık; diğer tüm import'lardan önce çalışmalı.

    - mp.freeze_support: RL sandbox'ı ayrı süreç açar, .exe bu süreçleri tanımalı.
    - ``exe -m coverage|pytest ...``: TestRunner ölçüm için ``sys.executable -m ...`` çalıştırır.
      Dondurulmuş uygulamada sys.executable .exe'nin kendisidir; bu yüzden .exe, ``-m`` ile
      çağrılınca arayüzü açmak yerine yorumlayıcı gibi davranıp modülü çalıştırır.
    """
    multiprocessing.freeze_support()
    if getattr(sys, "frozen", False) and len(sys.argv) > 2 and sys.argv[1] == "-m":
        import runpy

        module = sys.argv[2]
        sys.argv = [module, *sys.argv[3:]]
        runpy.run_module(module, run_name="__main__", alter_sys=True)
        sys.exit(0)


_frozen_entry()

from PySide6.QtWidgets import QApplication
from qt_material import apply_stylesheet

from app.controllers.analysis_controller import AnalysisController
from app.controllers.evaluation_controller import EvaluationController
from app.controllers.training_controller import TrainingController
from app.core.logger import get_logger
from app.views.main_window import MainWindow


SELFTEST_CODE = (
    "def sign(x: int):\n    if x > 0:\n        return 1\n    if x < 0:\n        return -1\n    return 0\n")
SELFTEST_TESTS = (
    "from sign import sign\n"
    "def test_pos(): assert sign(5) == 1\n"
    "def test_neg(): assert sign(-2) == -1\n")


def selftest() -> int:
    """``RLTestUretimi.exe --selftest``: arayüzsüz duman testi (RL sandbox'ı + TestRunner + mutation).

    Paketlenmiş .exe'de ayrı süreçlerin (sandbox, pytest, coverage) çalıştığını doğrular.
    """
    from app.models.rl.sandbox import Sandbox
    from app.models.test_runner import TestRunner

    with Sandbox(call_timeout=2.0) as sandbox:
        sandbox.load(SELFTEST_CODE, "sign")
        call = sandbox.call("sign", (5,))
    run = TestRunner(mutation=True).run(SELFTEST_CODE, SELFTEST_TESTS, "sign")
    import torch
    from stable_baselines3 import DQN  # noqa: F401  (RL eğitimi için yüklenebiliyor mu)

    print(f"torch {torch.__version__}, stable-baselines3 yuklendi")
    print(f"sandbox: {call.status} {call.value_repr}")
    print(f"testrunner: derlendi={run.compiled} gecen={run.passed}/{run.total} satir={run.line_coverage} "
          f"dal={run.branch_coverage} mutation={run.mutation_score}")
    ok = call.status == "return" and run.compiled and run.passed == 2 and run.line_coverage is not None
    print("SELFTEST", "TAMAM" if ok else "BASARISIZ")
    return 0 if ok else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    get_logger().info("uygulama başlatılıyor")
    app = QApplication(sys.argv)
    apply_stylesheet(app, theme="light_blue.xml")

    window = MainWindow()
    controller = AnalysisController(window)  # noqa: F841  (pencere kapanana kadar yaşar)
    training = TrainingController(window)  # noqa: F841
    evaluation = EvaluationController(window)  # noqa: F841
    window.show()
    if len(sys.argv) > 1:
        window.file_selected.emit(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
