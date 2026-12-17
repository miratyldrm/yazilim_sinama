"""TestGenEnv: test uretimi icin Gymnasium ortami (US3).

Bir bolum = bir kod ornegi icin test paketi olusturmak.
  reset   ornegi sandbox'a yukler; baslangic kapsami yalnizca import ile calisan satirlardir
  step    eylem = girdi stratejisi (inputs.STRATEGIES). Ortam en cok eksigi olan fonksiyonu
          secer, stratejiye gore arguman uretir ve fonksiyonu cagirir. Cagri yeni satir
          veya dal kapsiyorsa donus degeri (ya da istisna) ile birlikte pakete test olarak
          eklenir
  odul    kapsam artisi - adim maliyeti - cezalar (bkz. reward.py)
  bitis   tam kapsam (terminated); adim siniri veya art arda kazancsiz adimlar (truncated)

Gozlem kod metnini degil sayisal ozetini tasir (kapsam, kalan adim, hedef fonksiyonun
parametre turleri, bu bolumde hangi strateji ne kadar ise yaradi); boylece ayni ajan
gormedigi kodlarda da kullanilabilir. ``branch_features=True`` ile hedef fonksiyonda
henuz kapsanmamis dallarin kosul turleri de eklenir (BRANCH_FEATURES, Hafta 9).
"""
from __future__ import annotations

import ast
import random
from dataclasses import dataclass, field

import gymnasium as gym
import numpy as np

from app.core.config import ConfigManager
from app.core.logger import get_logger
from app.models.data_loader import CodeSample
from app.models.rl import reward as rw
from app.models.rl.inputs import KINDS, STRATEGIES, Literals, Target, analyze, make_args
from app.models.rl.sandbox import CallResult, Sandbox, SandboxError

log = get_logger(__name__)

OUTCOMES = ("gain", "no_gain", "duplicate", "error")
# Parametre turu yanlis secildiginde gelen istisnalar
_TYPE_ERRORS = ("TypeError", "AttributeError")


@dataclass
class GeneratedTest:
    function: str
    args: tuple
    status: str                     # "return" veya "raise"
    expected: str = ""              # donus degerinin repr'i
    literal: bool = False           # expected teste sabit olarak yazilabilir mi
    value_type: str = ""
    exception: str = ""
    builtin_exception: bool = False
    strategy: str = ""
    new_lines: int = 0
    new_branches: int = 0


@dataclass
class EpisodeLog:
    sample_id: str
    steps: int = 0
    reward: float = 0.0
    tests: int = 0
    line_coverage: float = 0.0              # 0-100, sandbox olcumu
    branch_coverage: float | None = None    # 0-100; dal yoksa None
    base_line_coverage: float = 0.0         # yalnizca import ile
    actions: list[int] = field(default_factory=list)


class TestGenEnv(gym.Env):
    __test__ = False  # pytest bu sinifi test sinifi sanmasin

    metadata = {"render_modes": []}

    def __init__(self, samples: list[CodeSample], max_steps: int | None = None,
                 patience: int | None = None, seed: int | None = None,
                 sandbox: Sandbox | None = None,
                 reward: rw.RewardConfig | str | dict | None = None,
                 branch_features: bool | None = None):
        """Verilmeyen parametreler config'teki rl.* degerlerinden alinir. ``reward``:
        RewardConfig, hazir ayar adi (reward.PRESETS) veya alan sozlugu."""
        cfg = ConfigManager()
        self.samples = list(samples)
        self.max_steps = cfg.get("rl.max_steps") if max_steps is None else max_steps
        self.patience = cfg.get("rl.patience") if patience is None else patience
        self.sandbox = sandbox or Sandbox(cfg.get("rl.call_timeout"))
        self.reward_config = rw.resolve(cfg.get("rl.reward") if reward is None else reward)
        self._rng = random.Random(cfg.get("rl.seed") if seed is None else seed)
        self.branch_features = bool(cfg.get("rl.branch_features") if branch_features is None
                                    else branch_features)
        self._analysis: dict[str, tuple[list[Target], Literals]] = {}
        self._conditions: dict[str, dict[int, frozenset[str]]] = {}   # ornek -> dal satiri -> ozellik
        self._unusable: dict[str, str] = {}     # ornek kimligi -> neden

        self.action_space = gym.spaces.Discrete(len(STRATEGIES))
        dim = OBS_DIM_BRANCH if self.branch_features else OBS_DIM
        self.observation_space = gym.spaces.Box(0.0, 1.0, (dim,), np.float32)
        self.sample: CodeSample | None = None
        self.tests: list[GeneratedTest] = []

    # ------------------------------------------------------------------ gym

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        """``options={"sample": CodeSample}`` ile belirli bir ornek; yoksa rastgele biri."""
        super().reset(seed=seed)
        if seed is not None:
            self._rng.seed(seed)
        if options and options.get("sample") is not None:
            sample = options["sample"]
            if not self._load(sample):
                raise ValueError(f"{sample.id}: {self._unusable[sample.id]}")
        else:
            sample = self._load_random()

        self.sample = sample
        self.tests = []
        self._steps = self._streak = 0
        self._total_reward = 0.0
        self._last_outcome: str | None = None
        self._used = [0] * len(STRATEGIES)
        self._gains = [0] * len(STRATEGIES)
        self._actions: list[int] = []
        self._seen: set[tuple[str, str]] = set()
        self._fails = {t.name: 0 for t in self._targets}
        self._last_args: dict[str, tuple] = {}
        self._target = self._pick_target()
        return self._observation(), self._info()

    def step(self, action):
        action = int(action)
        strategy, target = STRATEGIES[action], self._target
        kept = [t.args for t in self.tests if t.function == target.name]
        previous = self._rng.choice(kept) if kept else self._last_args.get(target.name)
        args = make_args(target, strategy, self._rng, self._lits, previous)
        self._last_args[target.name] = args

        before = (len(self._lines), len(self._branches))
        outcome = self._execute(target, strategy, args)
        self._steps += 1
        self._used[action] += 1
        self._actions.append(action)
        self._last_outcome = outcome
        if outcome == "gain":
            self._gains[action] += 1
            self._streak = self._fails[target.name] = 0
        else:
            self._streak += 1
            self._fails[target.name] += 1

        terminated = self._lines >= self._statements and self._branches >= self._all_branches
        truncated = not terminated and (self._steps >= self.max_steps or self._streak >= self.patience)
        reward = self._reward(before, outcome, terminated)
        self._total_reward += reward
        self._target = self._pick_target()
        info = self._info() | {"outcome": outcome, "strategy": strategy, "target": target.name}
        if terminated or truncated:
            info["episode_log"] = self.episode_log()
        return self._observation(), reward, terminated, truncated, info

    def close(self) -> None:
        self.sandbox.close()

    # ------------------------------------------------------------------ sonuclar

    @property
    def line_coverage(self) -> float:
        return 100.0 * len(self._lines) / len(self._statements) if self._statements else 100.0

    @property
    def branch_coverage(self) -> float | None:
        if not self._all_branches:
            return None
        return 100.0 * len(self._branches) / len(self._all_branches)

    @property
    def module_name(self) -> str:
        """Testlerin import ettigi ad. ``pkg.mod`` duzlestirilir: paket klasoru olusturmak
        kurulu gercek paketi (sympy, django...) golgelerdi."""
        return self.sample.module_name.replace(".", "_")

    def tests_code(self) -> str:
        """Bolumde biriken testler, pytest dosyasi olarak."""
        return render_tests(self.module_name, self.tests)

    def episode_log(self) -> EpisodeLog:
        return EpisodeLog(
            sample_id=self.sample.id, steps=self._steps, reward=self._total_reward,
            tests=len(self.tests), line_coverage=self.line_coverage,
            branch_coverage=self.branch_coverage, base_line_coverage=self._base_line_coverage,
            actions=list(self._actions),
        )

    @property
    def unusable(self) -> dict[str, str]:
        """Yuklenemeyen veya cagrilacak fonksiyonu olmayan ornekler ve nedenleri."""
        return dict(self._unusable)

    # ------------------------------------------------------------------ adimlar

    def _load_random(self) -> CodeSample:
        candidates = [s for s in self.samples if s.id not in self._unusable]
        self._rng.shuffle(candidates)
        for sample in candidates:
            if self._load(sample):
                return sample
        raise ValueError("kullanilabilir ornek yok: " + "; ".join(
            f"{k}: {v}" for k, v in list(self._unusable.items())[:3]))

    def _load(self, sample: CodeSample) -> bool:
        if sample.id in self._unusable:
            return False
        try:
            if sample.id not in self._analysis:
                self._analysis[sample.id] = analyze(sample.code, sample.entry_point)
                self._conditions[sample.id] = branch_conditions(sample.code)
            targets, lits = self._analysis[sample.id]
            if not targets:
                raise SandboxError("cagrilabilecek fonksiyon yok")
            info = self.sandbox.load(sample.code, sample.module_name.replace(".", "_"),
                                     sample.meta.get("paths", ()))
        except (SandboxError, SyntaxError, ValueError) as e:
            self._unusable[sample.id] = str(e)
            log.debug("%s atlandi: %s", sample.id, e)
            return False
        self._targets, self._lits = targets, lits
        self._statements, self._all_branches = info.statements, info.branches
        self._lines, self._branches = set(info.executed_lines), set(info.executed_branches)
        self._base_line_coverage = 100.0 * len(self._lines) / len(self._statements) if self._statements else 100.0
        self._missing_at_reset = (len(self._statements - self._lines),
                                  len(self._all_branches - self._branches))
        return True

    def _execute(self, target: Target, strategy: str, args: tuple) -> str:
        key = (target.name, repr(args))
        if key in self._seen:
            return "duplicate"
        self._seen.add(key)
        result = self.sandbox.call(target.name, args)
        if result.status in ("timeout", "crash"):
            return "error"
        if result.status == "return":
            target.settled = True
        elif result.exception in _TYPE_ERRORS and not target.settled:
            target.retype()
        new_lines = result.executed_lines - self._lines
        new_branches = result.executed_branches - self._branches
        if not new_lines and not new_branches:
            return "no_gain"
        self._lines |= new_lines
        self._branches |= new_branches
        self.tests.append(_to_test(target, args, strategy, result, len(new_lines), len(new_branches)))
        return "gain"

    def _reward(self, before: tuple[int, int], outcome: str, terminated: bool) -> float:
        lines = rw.Progress(len(self._lines) - before[0], len(self._statements), self._missing_at_reset[0])
        branches = rw.Progress(len(self._branches) - before[1], len(self._all_branches),
                               self._missing_at_reset[1])
        return rw.compute(self.reward_config, lines, branches, outcome, terminated)

    def _missing(self, target: Target) -> int:
        return sum(1 for line in self._statements - self._lines
                   if target.start_line <= line <= target.end_line)

    def _pick_target(self) -> Target:
        """En cok eksik satiri olan fonksiyon; ust uste kazanc getirmeyenin onceligi duser."""
        def score(t: Target) -> float:
            return (self._missing(t) + 0.1) / (1 + self._fails[t.name])
        return max(self._targets, key=score)

    def _observation(self) -> np.ndarray:
        t = self._target
        kinds = [t.resolved(p).name for p in t.params]
        kinds = ["list" if k == "tuple" else k for k in kinds]
        size = t.end_line - t.start_line + 1
        branch = self.branch_coverage
        obs = [
            self.line_coverage / 100.0,
            (self.line_coverage if branch is None else branch) / 100.0,
            float(branch is not None),
            self._steps / self.max_steps,
            min(1.0, len(self.tests) / self.max_steps),
            min(1.0, self._streak / self.patience),
            *(float(self._last_outcome == o) for o in OUTCOMES),
            min(1.0, len(t.params) / 4),
            *(kinds.count(k) / len(kinds) if kinds else 0.0 for k in KINDS),
            float(any(p.kind.name == "any" for p in t.params) and not t.settled),
            float(bool(t.examples)),
            min(1.0, self._missing(t) / size),
            min(1.0, size / 50),
            min(1.0, len(self._lits.ints) / 10),
            min(1.0, len(self._lits.strs) / 10),
            min(1.0, len(self._statements) / 200),
            min(1.0, len(self._all_branches) / 60),
            *(min(1.0, u / self.max_steps) for u in self._used),
            *(g / u if u else 0.0 for g, u in zip(self._gains, self._used)),
        ]
        if self.branch_features:
            obs += self._branch_observation(t)
        return np.asarray(obs, dtype=np.float32)

    def _branch_observation(self, t: Target) -> list[float]:
        """Hedefte kapsanmamis dal kaynaklarinin kacinda her kosul turu var (oran) ve
        hic kapsanmamis dal kalmadi mi."""
        conditions = self._conditions[self.sample.id]
        sources = {src for src, _ in self._all_branches - self._branches
                   if t.start_line <= src <= t.end_line}
        found = [conditions.get(src, frozenset()) for src in sources]
        return [*(sum(f in c for c in found) / len(found) if found else 0.0 for f in BRANCH_FEATURES),
                float(not found)]

    def _info(self) -> dict:
        return {
            "sample_id": self.sample.id,
            "line_coverage": self.line_coverage,
            "branch_coverage": self.branch_coverage,
            "tests": len(self.tests),
        }


OBS_DIM = 6 + len(OUTCOMES) + 1 + len(KINDS) + 8 + 2 * len(STRATEGIES)

# Dal kosulu turleri: ajan hangi stratejinin eksik dali acabilecegini buradan gorebilir
BRANCH_FEATURES = (
    "int_const",    # x == 7, x > 10        -> literal, boundary
    "zero_neg",     # x < 0, x == 0         -> zero, negative
    "str_const",    # s == "a", s.startswith(...)
    "len",          # len(x) > 3            -> large, small
    "type_check",   # isinstance(x, int)    -> mixed
    "membership",   # c in "aeiou"          -> literal
    "none",         # x is None
    "truthiness",   # if not lst            -> zero (bos deger)
    "modulo",       # n % 2 == 0            -> special
    "loop",         # for / while: dongu hic girilmedi ya da hep girildi
)
OBS_DIM_BRANCH = OBS_DIM + len(BRANCH_FEATURES) + 1
_STR_METHODS = {"startswith", "endswith", "isdigit", "isalpha", "isalnum", "isupper", "islower",
                "isspace", "istitle"}


def branch_conditions(source: str) -> dict[int, frozenset[str]]:
    """Dal kaynagi olan satir (if/elif/while/for; coverage.py'nin yay kaynagi) -> kosul turleri."""
    out: dict[int, frozenset[str]] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.For, ast.AsyncFor)):
            out[node.lineno] = frozenset({"loop"})
        elif isinstance(node, (ast.If, ast.While)):
            found = _condition_kinds(node.test)
            if isinstance(node, ast.While):
                found.add("loop")
            out[node.lineno] = frozenset(found)
    return out


def _condition_kinds(test: ast.expr) -> set[str]:
    found: set[str] = set()
    parts = test.values if isinstance(test, ast.BoolOp) else [test]
    for part in parts:
        bare = part.operand if isinstance(part, ast.UnaryOp) and isinstance(part.op, ast.Not) else part
        if isinstance(bare, (ast.Name, ast.Attribute, ast.Subscript)):
            found.add("truthiness")
    for node in ast.walk(test):
        if isinstance(node, ast.Compare):
            for v in (node.left, *node.comparators):
                if not _is_constant(v):
                    continue
                c = _constant(v)
                if isinstance(c, str):
                    found.add("str_const")
                elif c is None:
                    found.add("none")
                elif isinstance(c, (int, float)) and not isinstance(c, bool):
                    found.add("zero_neg" if c <= 0 else "int_const")
            if any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                found.add("membership")
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if name == "len":
                found.add("len")
            elif name in ("isinstance", "type", "callable", "hasattr"):
                found.add("type_check")
            elif name in _STR_METHODS:
                found.add("str_const")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            found.add("modulo")
    return found


def _is_constant(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) or (
        isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant))


def _constant(node: ast.expr):
    """Sabitin degeri; eksi isaretli sayi dahil."""
    if isinstance(node, ast.UnaryOp):
        return -node.operand.value if isinstance(node.operand.value, (int, float)) else None
    return node.value


def _to_test(target: Target, args: tuple, strategy: str, result: CallResult,
             new_lines: int, new_branches: int) -> GeneratedTest:
    return GeneratedTest(
        function=target.name, args=args, status=result.status, expected=result.value_repr,
        literal=result.literal, value_type=result.value_type, exception=result.exception,
        builtin_exception=result.builtin_exception, strategy=strategy,
        new_lines=new_lines, new_branches=new_branches,
    )


def render_tests(module_name: str, tests: list[GeneratedTest]) -> str:
    """Testleri pytest dosyasina cevirir. Beklenen deger, fonksiyonun uretim anindaki
    davranisidir (regresyon testi)."""
    if not tests:
        # Test yokken de modul import edilsin: kapsam "yalnizca import" degeri olarak olculur
        return f"import {module_name}  # noqa: F401\n"
    lines = ["import pytest", "", f"from {module_name} import {', '.join(sorted({t.function for t in tests}))}"]
    for i, t in enumerate(tests, 1):
        call = f"{t.function}({', '.join(repr(a) for a in t.args)})"
        lines += ["", "", f"def test_{t.function}_{i}():"]
        if t.status == "raise":
            lines += [f"    with pytest.raises({t.exception if t.builtin_exception else 'Exception'}):",
                      f"        {call}"]
        elif not t.literal:
            lines.append(f"    assert type({call}).__name__ == {t.value_type!r}")
        elif _has_float(ast.literal_eval(t.expected)):
            lines.append(f"    assert {call} == pytest.approx({t.expected})")
        else:
            lines.append(f"    assert {call} == {t.expected}")
    return "\n".join(lines) + "\n"


def _has_float(value) -> bool:
    """pytest.approx'un destekledigi sekiller: float ya da duz sayi listesi / demeti."""
    if isinstance(value, float):
        return True
    return (isinstance(value, (list, tuple)) and any(isinstance(v, float) for v in value)
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value))
