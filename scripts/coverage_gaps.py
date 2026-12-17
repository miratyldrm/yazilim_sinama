"""Hafta 9: TestGenEval test orneklerinde kapsanmayan satirlar nerede?

Ana deneyde (scripts/experiments.py) RL ile rastgele uretim ayni kapsamda kaldi. Bu
script kapsanmayan satirlari kodun yapisina gore siniflandirir: ortamin hic cagirmadigi
sinif metotlari mi, hedef alinmayan (``_`` ile baslayan, guvenli olmayan) fonksiyonlar mi,
yoksa hedef fonksiyonlarin icindeki satirlar mi (girdi secimiyle kapsanabilecek olanlar).

Testler ana deneyle ayni sekilde uretilir (seed 0, mutation kapali), TestRunner ile olculur.

    python scripts/coverage_gaps.py
    python scripts/coverage_gaps.py --model runs/models/dqn_TestGenEval_s0.zip

Cikti: runs/experiments/TestGenEval_gaps.csv (politika x kategori)
"""
from __future__ import annotations

import argparse
import ast
import collections
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import ConfigManager  # noqa: E402
from app.models.data_loader import load_dataset  # noqa: E402
from app.models.rl.agent import as_policy, generate_for_dataset, load_agent  # noqa: E402
from app.models.rl.env import TestGenEnv  # noqa: E402
from app.models.rl.inputs import analyze  # noqa: E402
from app.models.test_runner import TestRunner  # noqa: E402

DATASET = "TestGenEval"
CATEGORIES = ("hedef fonksiyon", "hedef disi fonksiyon", "sinif", "modul seviyesi")


def line_categories(source: str) -> dict[int, str]:
    """Satir -> kategori. Yalnizca ust duzey tanimlar; ic ice tanimlar disaridakinin kategorisini alir."""
    tree = ast.parse(source)
    targets = {t.name for t in analyze(source)[0]}
    out: dict[int, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            category = "sinif"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            category = "hedef fonksiyon" if node.name in targets else "hedef disi fonksiyon"
        else:
            continue
        # dekoratorler ve def satiri import'ta calisir; govde satirlari onemli
        for line in range(node.lineno, (node.end_lineno or node.lineno) + 1):
            out[line] = category
    return out


def main() -> None:
    cfg = ConfigManager()
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=str(cfg.path("paths.models_dir") / f"dqn_{DATASET}_s0.zip"))
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    out_dir = cfg.path("paths.runs_dir") / "experiments"
    usable_path = out_dir / f"usable_{DATASET}.json"
    if not usable_path.is_file():
        usable_path = ROOT / "docs" / "results" / usable_path.name
    test_ids = set(json.loads(usable_path.read_text(encoding="utf-8"))["test"])
    samples = [s for s in load_dataset(DATASET) if s.id in test_ids]

    env = TestGenEnv(samples, seed=0)
    runner = TestRunner(mutation=False)
    rows = []
    try:
        for label, policy in (("dqn", as_policy(load_agent(args.model))), ("rastgele", None)):
            statements: collections.Counter[str] = collections.Counter()
            missing: collections.Counter[str] = collections.Counter()
            for g in generate_for_dataset(env, samples, policy, 1000 * args.seed, runner):
                source = next(s.code for s in samples if s.id == g.sample_id)
                cats = line_categories(source)
                missing_lines = set(g.run.missing_lines)
                for line in set(g.run.executed_lines) | missing_lines:
                    category = cats.get(line, "modul seviyesi")
                    statements[category] += 1
                    missing[category] += line in missing_lines
            total_missing = sum(missing.values())
            print(f"\n{label}: {len(samples)} ornek, {sum(statements.values())} satir, "
                  f"{total_missing} kapsanmayan")
            for c in CATEGORIES:
                rows.append({"policy": label, "category": c, "statements": statements[c],
                             "missing": missing[c], "covered_pct": _pct(statements[c] - missing[c], statements[c]),
                             "share_of_missing_pct": _pct(missing[c], total_missing)})
                print(f"  {c:22} satir={statements[c]:6d} kapsanmayan={missing[c]:6d} "
                      f"kapsam={rows[-1]['covered_pct']:5.1f}% eksiklerin={rows[-1]['share_of_missing_pct']:5.1f}%")
    finally:
        env.close()

    path = out_dir / f"{DATASET}_gaps.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nCSV: {path.relative_to(ROOT)}")


def _pct(part: int, whole: int) -> float:
    return 100.0 * part / whole if whole else 0.0


if __name__ == "__main__":
    main()
