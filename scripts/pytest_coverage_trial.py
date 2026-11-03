"""Hafta 2 on denemesi: TestRunner'i HumanEval ornekleri uzerinde calistirir.

Her ornek icin iki durum olculur:
  reference  veri setinin kendi testleri (ust sinir)
  import     yalnizca modulu import eden bos test (alt sinir)
RL odulunun alacagi kapsam araligini ve tek calistirma suresini gormek icindir.
Hafta 5: --mutation ile mutation score, saf test suresi ve derleme orani.

    python scripts/pytest_coverage_trial.py --limit 20
    python scripts/pytest_coverage_trial.py --limit 20 --mutation
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.models.data_loader import load_dataset  # noqa: E402
from app.models.test_runner import TestRunner, aggregate  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="HumanEval")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--timeout", type=float, default=30)
    ap.add_argument("--mutation", action="store_true", help="mutation score da olculsun")
    ap.add_argument("--max-mutants", type=int, default=None)
    args = ap.parse_args()

    samples = [s for s in load_dataset(args.dataset) if s.standalone][: args.limit]
    runner = TestRunner(timeout=args.timeout, mutation=args.mutation, max_mutants=args.max_mutants)

    rows, results = [], {"reference": [], "import": []}
    for s in samples:
        for mode, tests in (("reference", s.tests or ""),
                            ("import", f"import {s.module_name}\n\ndef test_import():\n    pass\n")):
            r = runner.run_sample(s, tests)
            results[mode].append(r)
            rows.append({"id": s.id, "mode": mode} | r.summary())
            mutation = (f" mut={_num(r.mutation_score):>5}% ({r.mutants_killed}/{r.mutants_total}, "
                        f"{r.mutation_duration:4.1f}s)" if args.mutation else "")
            print(f"{s.id:28} {mode:9} pass={r.passed}/{r.total} "
                  f"line={r.line_coverage or 0:5.1f}% branch={_num(r.branch_coverage):>5}%"
                  f"{mutation} {r.duration:5.2f}s")

    out = ROOT / "runs" / f"trial_{args.dataset}{'_mutation' if args.mutation else ''}.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        fields = list(rows[0])
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    print("\nOzet")
    for mode, res in results.items():
        a = aggregate(res)
        branched = sum(r.branch_coverage is not None for r in res)
        mutation = (f" ort. mutation={_num(a['mutation_score'])}% "
                    f"(ort. {_num(a['mutation_duration'], '.1f')}s)" if args.mutation else "")
        print(f"  {mode:9} n={a['runs']} derleme={100 * a['compile_rate']:.0f}% "
              f"ort. satir={_num(a['line_coverage'])}% ort. dal={_num(a['branch_coverage'])}% "
              f"(dalli {branched}){mutation} ort. sure={a['duration']:.2f}s "
              f"ort. test suresi={1000 * a['test_time']:.1f}ms")
    print(f"\nCSV: {out.relative_to(ROOT)}")


def _num(value: float | None, fmt: str = "5.1f") -> str:
    return "-" if value is None else format(value, fmt)


if __name__ == "__main__":
    main()
