"""TestRunner: bir kaynak modul ve test kodunu yalitilmis bir klasorde
pytest + coverage.py ile calistirir, sonuclari RunResult olarak dondurur.

Hafta 2 kapsami: tek calistirma, satir/dal kapsami, gecen/kalan test sayisi,
derleme kontrolu ve zaman asimi. Hafta 3: varsayilanlar ConfigManager'dan
(runner.*), calistirmalar Logger'a yazilir. Hafta 4: test bazinda sonuclar
(JUnit XML), eksik satir/dallar ve fonksiyon bazinda kapsam (coverage JSON),
paket icindeki moduller (``pkg.mod``). Hafta 5: mutation score
(app.models.mutation), saf test suresi ve toplu olcumde derleme orani
(``aggregate``).
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.core.config import ConfigManager
from app.core.logger import get_logger
from app.models import mutation as mut
from app.models.data_loader import CodeSample

log = get_logger(__name__)

TEST_FILE = "test_generated.py"

# pytest cikis kodlari (pytest.ExitCode)
EXIT_NO_TESTS = 5


@dataclass
class TestCaseResult:
    __test__ = False  # pytest bu sinifi test sinifi sanmasin

    name: str
    outcome: str                    # "passed", "failed", "error" veya "skipped"
    duration: float = 0.0
    message: str = ""               # basarisizlik / hata mesajinin ilk satiri
    classname: str = ""             # JUnit classname: "test_generated" veya "test_generated.TestX"

    @property
    def nodeid(self) -> str:
        """pytest dugum kimligi: ``test_generated.py::TestX::test_a``."""
        return "::".join([TEST_FILE, *self.classname.split(".")[1:], self.name])


@dataclass
class FunctionCoverage:
    name: str                       # "f", "Sinif.metot"
    start_line: int
    num_statements: int
    covered_lines: int
    num_branches: int
    covered_branches: int
    missing_lines: list[int] = field(default_factory=list)

    @property
    def line_coverage(self) -> float | None:
        return 100.0 * self.covered_lines / self.num_statements if self.num_statements else None

    @property
    def branch_coverage(self) -> float | None:
        return 100.0 * self.covered_branches / self.num_branches if self.num_branches else None


@dataclass
class RunResult:
    compiled: bool = False          # kaynak ve test kodu derlenebildi mi
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration: float = 0.0           # saniye, pytest + coverage toplam (surec baslatma dahil)
    test_time: float = 0.0          # saniye, yalnizca testlerin kendi suresi (JUnit toplami)
    timed_out: bool = False
    exit_code: int | None = None    # pytest cikis kodu; zaman asimi veya derleme hatasinda None
    line_coverage: float | None = None    # 0-100
    branch_coverage: float | None = None  # 0-100; dal yoksa None
    covered_lines: int = 0
    num_statements: int = 0
    covered_branches: int = 0
    num_branches: int = 0
    executed_lines: list[int] = field(default_factory=list)
    missing_lines: list[int] = field(default_factory=list)
    missing_branches: list[tuple[int, int]] = field(default_factory=list)  # (kaynak, hedef); hedef<0: cikis
    functions: list[FunctionCoverage] = field(default_factory=list)
    test_cases: list[TestCaseResult] = field(default_factory=list)
    mutation_score: float | None = None   # 0-100; mutation kapaliysa veya olculemediyse None
    mutants_total: int = 0
    mutants_killed: int = 0         # zaman asimina ugrayanlar dahil
    mutants_survived: int = 0       # kapsanmayan satirdakiler dahil
    mutants_timeout: int = 0
    mutants_no_coverage: int = 0
    mutation_duration: float = 0.0
    mutants: list[mut.Mutant] = field(default_factory=list)
    message: str = ""               # derleme hatasi, zaman asimi veya pytest ciktisinin sonu

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errors + self.skipped

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    def summary(self) -> dict:
        """Tek satirlik sayisal ozet (CSV, arayuz tablosu)."""
        skip = {"executed_lines", "missing_lines", "missing_branches", "functions", "test_cases",
                "mutants", "message"}
        return {k: v for k, v in asdict(self).items() if k not in skip} | {
            "total": self.total, "pass_rate": self.pass_rate,
        }

    def to_dict(self) -> dict:
        return asdict(self) | {"total": self.total, "pass_rate": self.pass_rate}


class TestRunner:
    __test__ = False  # pytest bu sinifi test sinifi sanmasin

    def __init__(self, timeout: float | None = None, python: str | None = None,
                 keep_workdir: bool | None = None, branch: bool | None = None,
                 mutation: bool | None = None, max_mutants: int | None = None):
        """Verilmeyen parametreler config'teki runner.* ve mutation.* degerlerinden alinir."""
        cfg = ConfigManager()
        self.timeout = cfg.get("runner.timeout") if timeout is None else timeout
        self.python = python or cfg.get("runner.python") or sys.executable
        self.keep_workdir = cfg.get("runner.keep_workdir") if keep_workdir is None else keep_workdir
        self.branch = cfg.get("runner.branch") if branch is None else branch
        self.mutation = cfg.get("mutation.enabled") if mutation is None else mutation
        self.max_mutants = cfg.get("mutation.max_mutants") if max_mutants is None else max_mutants
        self.mutant_timeout = cfg.get("mutation.timeout")
        self.mutation_workers = max(1, cfg.get("mutation.workers") or os.cpu_count() or 1)
        self.mutation_seed = cfg.get("mutation.seed")

    def run_sample(self, sample: CodeSample, tests: str | None = None) -> RunResult:
        """Bir veri seti ornegini verilen testlerle (yoksa hazir testlerle) calistirir."""
        return self.run(sample.code, (sample.tests or "") if tests is None else tests, sample.module_name,
                        sample.meta.get("paths", ()))

    def run(self, source: str, tests: str, module_name: str = "target", paths: Sequence[str] = ()) -> RunResult:
        """``paths``: test edilen modulun kendi importlari icin import yoluna eklenen klasorler
        (conftest.py ile; PYTHONPATH ust surecten devralinmaz)."""
        result = RunResult()
        module_file = Path(*module_name.split(".")).with_suffix(".py")
        err = self._compile_error(source, module_file.as_posix()) or self._compile_error(tests, TEST_FILE)
        if err:
            result.message = err
            log.debug("%s: derlenemedi (%s)", module_name, err)
            return result
        result.compiled = True

        workdir = Path(tempfile.mkdtemp(prefix="testgen_"))
        try:
            self._write_module(workdir, module_file, source)
            (workdir / TEST_FILE).write_text(tests, encoding="utf-8")
            if paths:
                (workdir / "conftest.py").write_text(
                    f"import sys\n\nsys.path.extend(p for p in {list(paths)!r} if p not in sys.path)\n",
                    encoding="utf-8")
            self._run_pytest(workdir, module_name, result)
            self._read_junit(workdir / "report.xml", result)
            self._read_coverage(workdir, module_file, result)
            if self.mutation:
                self._run_mutation(workdir, module_file, source, result)
        finally:
            if self.keep_workdir:
                result.message += f"\nworkdir: {workdir}"
            else:
                shutil.rmtree(workdir, ignore_errors=True)
        # RL egitiminde binlerce calistirma olacak; varsayilan INFO seviyesinde gorunmesin
        log.debug(
            "%s: %d/%d gecti, satir=%s dal=%s mutation=%s, %.2f sn%s",
            module_name, result.passed, result.total,
            _pct(result.line_coverage), _pct(result.branch_coverage), _pct(result.mutation_score),
            result.duration + result.mutation_duration, " (zaman asimi)" if result.timed_out else "",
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

    @staticmethod
    def _write_module(workdir: Path, module_file: Path, source: str) -> None:
        """``pkg.mod`` icin pkg/__init__.py ve pkg/mod.py olusturur."""
        path = workdir / module_file
        path.parent.mkdir(parents=True, exist_ok=True)
        for parent in module_file.parents:
            if parent != Path("."):
                (workdir / parent / "__init__.py").touch()
        path.write_text(source, encoding="utf-8")

    def _run_pytest(self, workdir: Path, module_name: str, result: RunResult) -> None:
        cmd = [
            self.python, "-m", "coverage", "run", *(["--branch"] if self.branch else []),
            f"--source={module_name}",
            "-m", "pytest", TEST_FILE, "-q", "-p", "no:cacheprovider", "--junitxml=report.xml",
        ]
        start = time.perf_counter()
        try:
            # errors="replace": test edilen kodun ciktisi konsol kodlamasinda olmayabilir
            proc = subprocess.run(cmd, cwd=workdir, env=_env(), capture_output=True, text=True,
                                  errors="replace", timeout=self.timeout)
            result.exit_code = proc.returncode
            result.message = (proc.stdout + proc.stderr)[-2000:]
            if proc.returncode == EXIT_NO_TESTS:
                result.message = "test bulunamadi\n" + result.message
        except subprocess.TimeoutExpired:
            result.timed_out = True
            result.message = f"zaman asimi ({self.timeout} sn)"
            log.warning("%s: zaman asimi (%s sn)", module_name, self.timeout)
        result.duration = time.perf_counter() - start

    @staticmethod
    def _read_junit(path: Path, result: RunResult) -> None:
        if not path.exists():
            return
        for case in ET.parse(path).getroot().iter("testcase"):
            outcome, message = "passed", ""
            for tag in ("failure", "error", "skipped"):
                node = case.find(tag)
                if node is not None:
                    outcome = "failed" if tag == "failure" else tag
                    message = (node.get("message") or node.text or "").strip().split("\n")[0]
                    break
            result.test_cases.append(TestCaseResult(
                name=case.get("name", ""),
                outcome=outcome,
                duration=float(case.get("time") or 0),
                message=message,
                classname=case.get("classname", ""),
            ))
        counts = {o: sum(c.outcome == o for c in result.test_cases)
                  for o in ("passed", "failed", "error", "skipped")}
        result.passed, result.failed = counts["passed"], counts["failed"]
        result.errors, result.skipped = counts["error"], counts["skipped"]
        result.test_time = sum(c.duration for c in result.test_cases)

    def _read_coverage(self, workdir: Path, module_file: Path, result: RunResult) -> None:
        if not (workdir / ".coverage").exists():
            return
        subprocess.run(
            [self.python, "-m", "coverage", "json", "-q", "-o", "coverage.json"],
            cwd=workdir, capture_output=True, timeout=self.timeout,
        )
        cov_file = workdir / "coverage.json"
        if not cov_file.exists():
            return
        data = json.loads(cov_file.read_text(encoding="utf-8"))
        totals = data["totals"]
        result.covered_lines = totals["covered_lines"]
        result.num_statements = totals["num_statements"]
        result.covered_branches = totals.get("covered_branches", 0)
        result.num_branches = totals.get("num_branches", 0)
        if result.num_statements:
            result.line_coverage = 100.0 * result.covered_lines / result.num_statements
        if result.num_branches:
            result.branch_coverage = 100.0 * result.covered_branches / result.num_branches

        info = next((v for k, v in data["files"].items() if Path(k) == module_file), None)
        if info is None:
            return
        result.executed_lines = info["executed_lines"]
        result.missing_lines = info["missing_lines"]
        result.missing_branches = [tuple(b) for b in info.get("missing_branches", [])]
        # Fonksiyon bazinda kapsam coverage 7.6+ ile gelir; "" modul seviyesindeki kod
        for name, fn in info.get("functions", {}).items():
            if not name:
                continue
            s = fn["summary"]
            result.functions.append(FunctionCoverage(
                name=name,
                start_line=fn.get("start_line", 0),
                num_statements=s["num_statements"],
                covered_lines=s["covered_lines"],
                num_branches=s.get("num_branches", 0),
                covered_branches=s.get("covered_branches", 0),
                missing_lines=fn["missing_lines"],
            ))

    def _run_mutation(self, workdir: Path, module_file: Path, source: str, result: RunResult) -> None:
        """Gecen testlerle mutantlari calistirir. Kalan testler mutantlarda da kalacagi icin
        disarida birakilir; hic gecen test yoksa mutation score olculmez."""
        if result.timed_out or result.passed == 0:
            result.message += "\nmutation: gecen test yok, olculmedi"
            return
        start = time.perf_counter()
        mutants = mut.select(mut.generate_mutants(source), self.max_mutants, self.mutation_seed)
        deselect = [arg for c in result.test_cases if c.outcome in ("failed", "error")
                    for arg in ("--deselect", c.nodeid)]
        cmd = [self.python, "-m", "pytest", TEST_FILE, "-x", "-q", "-p", "no:cacheprovider", *deselect]
        # Temel calistirmanin birkac kati; sonsuz donguye giren mutantlar zaman asimina dusar
        timeout = self.mutant_timeout or min(self.timeout, 3 * result.duration + 2)
        covered = set(result.executed_lines)

        to_run = []
        for m, code in mutants:
            if result.num_statements and m.line not in covered:
                m.status = mut.NO_COVERAGE
            else:
                to_run.append((m, code))

        # Her isci kendi klasorunde calisir; ayni modul dosyasina ayni anda yazilmasin
        workers = min(self.mutation_workers, len(to_run)) or 1
        dirs: queue.Queue[Path] = queue.Queue()
        for i in range(workers):
            d = workdir / f"_mutant{i}"
            self._write_module(d, module_file, source)
            shutil.copy(workdir / TEST_FILE, d / TEST_FILE)
            if (workdir / "conftest.py").exists():
                shutil.copy(workdir / "conftest.py", d / "conftest.py")
            dirs.put(d)

        def run_one(item: tuple[mut.Mutant, str]) -> None:
            m, code = item
            d = dirs.get()
            try:
                (d / module_file).write_text(code, encoding="utf-8")
                t = time.perf_counter()
                try:
                    proc = subprocess.run(cmd, cwd=d, env=_env(), capture_output=True, timeout=timeout)
                    m.status = mut.SURVIVED if proc.returncode == 0 else mut.KILLED
                except subprocess.TimeoutExpired:
                    m.status = mut.TIMEOUT
                m.duration = time.perf_counter() - t
            finally:
                dirs.put(d)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(run_one, to_run))

        mr = mut.MutationResult(mutants=[m for m, _ in mutants], duration=time.perf_counter() - start)
        result.mutants = mr.mutants
        result.mutation_score = mr.score
        result.mutants_total = mr.total
        result.mutants_timeout = mr.count(mut.TIMEOUT)
        result.mutants_killed = mr.count(mut.KILLED) + result.mutants_timeout
        result.mutants_no_coverage = mr.count(mut.NO_COVERAGE)
        result.mutants_survived = mr.count(mut.SURVIVED) + result.mutants_no_coverage
        result.mutation_duration = mr.duration


def aggregate(results: list[RunResult]) -> dict:
    """Birden fazla calistirmanin ozeti (US5): derleme orani, ortalama kapsam, mutation
    score ve sureler. Ortalamalar yalnizca degeri olan calistirmalar uzerinden alinir."""
    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    def present(attr: str) -> list[float]:
        return [getattr(r, attr) for r in results if getattr(r, attr) is not None]

    n = len(results)
    return {
        "runs": n,
        "compile_rate": sum(r.compiled for r in results) / n if n else None,
        "pass_rate": mean([r.pass_rate for r in results if r.total]),
        "line_coverage": mean(present("line_coverage")),
        "branch_coverage": mean(present("branch_coverage")),
        "mutation_score": mean(present("mutation_score")),
        "duration": mean([r.duration for r in results if r.compiled]),
        "test_time": mean([r.test_time for r in results if r.compiled]),
        "mutation_duration": mean([r.mutation_duration for r in results if r.mutation_score is not None]),
        "timeouts": sum(r.timed_out for r in results),
    }


def _env() -> dict[str, str]:
    # Ust surecin PYTHONPATH'i test edilen modulun yerine baska bir modulu getirmesin
    return {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | {"PYTHONDONTWRITEBYTECODE": "1"}


def _pct(value: float | None) -> str:
    return "-" if value is None else f"%{value:.1f}"
