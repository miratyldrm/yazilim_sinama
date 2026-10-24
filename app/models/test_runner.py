"""TestRunner iskeleti: bir kaynak modul ve test kodunu yalitilmis bir klasorde
pytest + coverage.py ile calistirir, sonuclari RunResult olarak dondurur.

Hafta 2 kapsami: tek calistirma, satir/dal kapsami, gecen/kalan test sayisi,
derleme kontrolu ve zaman asimi. Hafta 3: varsayilanlar ConfigManager'dan
(runner.*), calistirmalar Logger'a yazilir. Mutation score Hafta 5'te eklenecek.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path

from app.core.config import ConfigManager
from app.core.logger import get_logger
from app.models.data_loader import CodeSample

log = get_logger(__name__)

TEST_FILE = "test_generated.py"


@dataclass
class RunResult:
    compiled: bool = False          # kaynak ve test kodu derlenebildi mi
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration: float = 0.0           # saniye, pytest + coverage toplam
    timed_out: bool = False
    line_coverage: float | None = None    # 0-100
    branch_coverage: float | None = None  # 0-100; dal yoksa None
    covered_lines: int = 0
    num_statements: int = 0
    covered_branches: int = 0
    num_branches: int = 0
    message: str = ""               # derleme hatasi, zaman asimi veya pytest ciktisinin sonu

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errors + self.skipped

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def to_dict(self) -> dict:
        return asdict(self) | {"total": self.total, "pass_rate": self.pass_rate}


class TestRunner:
    __test__ = False  # pytest bu sinifi test sinifi sanmasin

    def __init__(self, timeout: float | None = None, python: str | None = None,
                 keep_workdir: bool | None = None, branch: bool | None = None):
        """Verilmeyen parametreler config'teki runner.* degerlerinden alinir."""
        cfg = ConfigManager()
        self.timeout = cfg.get("runner.timeout") if timeout is None else timeout
        self.python = python or cfg.get("runner.python") or sys.executable
        self.keep_workdir = cfg.get("runner.keep_workdir") if keep_workdir is None else keep_workdir
        self.branch = cfg.get("runner.branch") if branch is None else branch

    def run_sample(self, sample: CodeSample, tests: str | None = None) -> RunResult:
        """Bir veri seti ornegini verilen testlerle (yoksa hazir testlerle) calistirir."""
        return self.run(sample.code, (sample.tests or "") if tests is None else tests, sample.module_name)

    def run(self, source: str, tests: str, module_name: str = "target") -> RunResult:
        result = RunResult()
        err = self._compile_error(source, f"{module_name}.py") or self._compile_error(tests, TEST_FILE)
        if err:
            result.message = err
            log.info("%s: derlenemedi (%s)", module_name, err)
            return result
        result.compiled = True

        workdir = Path(tempfile.mkdtemp(prefix="testgen_"))
        try:
            (workdir / f"{module_name}.py").write_text(source, encoding="utf-8")
            (workdir / TEST_FILE).write_text(tests, encoding="utf-8")
            self._run_pytest(workdir, module_name, result)
            self._read_junit(workdir / "report.xml", result)
            self._read_coverage(workdir, result)
        finally:
            if self.keep_workdir:
                result.message += f"\nworkdir: {workdir}"
            else:
                shutil.rmtree(workdir, ignore_errors=True)
        log.info(
            "%s: %d/%d gecti, satir=%s dal=%s, %.2f sn%s",
            module_name, result.passed, result.total,
            _pct(result.line_coverage), _pct(result.branch_coverage), result.duration,
            " (zaman asimi)" if result.timed_out else "",
        )
        return result

    # ------------------------------------------------------------------ adimlar

    @staticmethod
    def _compile_error(code: str, filename: str) -> str | None:
        try:
            compile(code, filename, "exec")
        except (SyntaxError, ValueError) as e:
            return f"{filename}: {type(e).__name__}: {e}"
        return None

    def _run_pytest(self, workdir: Path, module_name: str, result: RunResult) -> None:
        cmd = [
            self.python, "-m", "coverage", "run", *(["--branch"] if self.branch else []),
            f"--source={module_name}",
            "-m", "pytest", TEST_FILE, "-q", "-p", "no:cacheprovider", "--junitxml=report.xml",
        ]
        start = time.perf_counter()
        try:
            proc = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=self.timeout)
            result.message = (proc.stdout + proc.stderr)[-2000:]
        except subprocess.TimeoutExpired:
            result.timed_out = True
            result.message = f"zaman asimi ({self.timeout} sn)"
            log.warning("%s: zaman asimi (%s sn)", module_name, self.timeout)
        result.duration = time.perf_counter() - start

    @staticmethod
    def _read_junit(path: Path, result: RunResult) -> None:
        if not path.exists():
            return
        root = ET.parse(path).getroot()
        suite = root if root.tag == "testsuite" else root.find("testsuite")
        if suite is None:
            return
        total = int(suite.get("tests", 0))
        result.failed = int(suite.get("failures", 0))
        result.errors = int(suite.get("errors", 0))
        result.skipped = int(suite.get("skipped", 0))
        result.passed = total - result.failed - result.errors - result.skipped

    def _read_coverage(self, workdir: Path, result: RunResult) -> None:
        if not (workdir / ".coverage").exists():
            return
        subprocess.run(
            [self.python, "-m", "coverage", "json", "-q", "-o", "coverage.json"],
            cwd=workdir, capture_output=True, timeout=self.timeout,
        )
        cov_file = workdir / "coverage.json"
        if not cov_file.exists():
            return
        totals = json.loads(cov_file.read_text(encoding="utf-8"))["totals"]
        result.covered_lines = totals["covered_lines"]
        result.num_statements = totals["num_statements"]
        result.covered_branches = totals.get("covered_branches", 0)
        result.num_branches = totals.get("num_branches", 0)
        if result.num_statements:
            result.line_coverage = 100.0 * result.covered_lines / result.num_statements
        if result.num_branches:
            result.branch_coverage = 100.0 * result.covered_branches / result.num_branches


def _pct(value: float | None) -> str:
    return "-" if value is None else f"%{value:.1f}"
