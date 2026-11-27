"""scripts/experiments.py çıktılarını (özet CSV, ayrıntı CSV, kullanılabilir alt küme JSON) okur (#24).

Dosyalar sırayla ``runs/experiments`` ve ``docs/results`` klasöründe aranır; ikincisi repoya
eklenen kopyadır, böylece uygulama deney çalıştırılmamış makinede de rapor gösterebilir.
"""
from __future__ import annotations

import collections
import csv
import json
import statistics
from pathlib import Path

from app.core.config import PROJECT_ROOT, ConfigManager

POLICY_ORDER = ["import", "rastgele", "dqn"]


def search_dirs() -> list[Path]:
    return [ConfigManager().path("paths.runs_dir") / "experiments", PROJECT_ROOT / "docs" / "results"]


def find_file(name: str, dirs: list[Path] | None = None) -> Path | None:
    for d in dirs if dirs is not None else search_dirs():
        if (d / name).is_file():
            return d / name
    return None


def list_experiments(dirs: list[Path] | None = None) -> list[str]:
    """``<ad>_summary.csv`` dosyası olan deney adları (ör. TestGenEval)."""
    names: set[str] = set()
    for d in dirs if dirs is not None else search_dirs():
        if d.is_dir():
            names.update(p.name[: -len("_summary.csv")] for p in d.glob("*_summary.csv"))
    return sorted(names)


def _number(text: str) -> float | str | None:
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        return text


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return [{k: _number(v) for k, v in row.items()} for row in csv.DictReader(f)]


def load_summary(name: str, dirs: list[Path] | None = None) -> list[dict]:
    """Politika başına bir satır; ``import``, ``rastgele``, ``dqn`` sırasıyla."""
    path = find_file(f"{name}_summary.csv", dirs)
    rows = read_csv(path) if path else []
    return sorted(rows, key=lambda r: POLICY_ORDER.index(r["policy"]) if r["policy"] in POLICY_ORDER else 99)


def load_usable(name: str, dirs: list[Path] | None = None) -> dict:
    path = find_file(f"usable_{name}.json", dirs)
    return json.loads(path.read_text(encoding="utf-8")) if path else {}


def repo_breakdown(name: str, metric: str = "line_coverage", dirs: list[Path] | None = None) -> dict[str, dict[str, float]]:
    """Depo -> politika -> ortalama ``metric`` (örnek ve seed ortalaması)."""
    path = find_file(f"{name}_runs.csv", dirs)
    if not path:
        return {}
    values: dict[str, dict[str, list[float]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    for row in read_csv(path):
        if row.get(metric) is not None and row.get("repo"):
            values[row["repo"]][row["policy"]].append(row[metric])
    return {repo: {p: statistics.mean(v) for p, v in by_policy.items()} for repo, by_policy in values.items()}


def verdict(rows: list[dict]) -> str:
    """RL ile rastgele üretimin satır kapsamı farkını tek cümleyle özetler."""
    by_policy = {r["policy"]: r for r in rows}
    rl, rnd = by_policy.get("dqn"), by_policy.get("rastgele")
    if not rl or not rnd or rl.get("line_coverage") is None or rnd.get("line_coverage") is None:
        return "RL ile rastgele üretim karşılaştırması için yeterli veri yok."
    diff = rl["line_coverage"] - rnd["line_coverage"]
    noise = max(rl.get("line_coverage_std") or 0.0, rnd.get("line_coverage_std") or 0.0)
    if abs(diff) <= noise:
        return (f"RL ile rastgele üretim arasında anlamlı fark yok (satır kapsamı farkı {diff:+.1f} puan, "
                f"seed'ler arası sapma ±{noise:.1f}).")
    better = "RL" if diff > 0 else "Rastgele üretim"
    return f"{better} daha iyi: satır kapsamı farkı {diff:+.1f} puan (seed'ler arası sapma ±{noise:.1f})."
