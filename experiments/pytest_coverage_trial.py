"""Hafta 2 on denemesi: TestRunner'i HumanEval ornekleri uzerinde calistirir.

Her ornek icin iki durum olculur:
  reference  veri setinin kendi testleri (ust sinir)
  import     yalnizca modulu import eden bos test (alt sinir)
RL odulunun alacagi kapsam araligini ve tek calistirma suresini gormek icindir.

    python experiments/pytest_coverage_trial.py --limit 20
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from testgen.data.schema import read_jsonl  # noqa: E402
from testgen.runner.test_runner import TestRunner  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="humaneval")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--timeout", type=float, default=30)
    args = ap.parse_args()

    path = ROOT / "data" / "processed" / f"{args.dataset}.jsonl"
    samples = [s for s in read_jsonl(path) if s.standalone][: args.limit]
    runner = TestRunner(timeout=args.timeout)

    rows = []
    for s in samples:
        for mode, tests in (("reference", s.reference_tests),
                            ("import", f"import {s.module_name}\n\ndef test_import():\n    pass\n")):
            r = runner.run_sample(s, tests)
            rows.append({"id": s.id, "mode": mode} | r.to_dict())
            print(f"{s.id:28} {mode:9} pass={r.passed}/{r.total} "
                  f"line={r.line_coverage or 0:5.1f}% branch={r.branch_coverage if r.branch_coverage is not None else float('nan'):5.1f}% "
                  f"{r.duration:5.2f}s")

    out = ROOT / "runs" / f"trial_{args.dataset}.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        fields = [k for k in rows[0] if k != "message"]
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    print("\nOzet")
    for mode in ("reference", "import"):
        sel = [r for r in rows if r["mode"] == mode]
        line = [r["line_coverage"] or 0 for r in sel]
        br = [r["branch_coverage"] for r in sel if r["branch_coverage"] is not None]
        dur = [r["duration"] for r in sel]
        print(f"  {mode:9} n={len(sel)} ort. satir={statistics.mean(line):5.1f}% "
              f"ort. dal={statistics.mean(br) if br else float('nan'):5.1f}% (dalli {len(br)}) "
              f"ort. sure={statistics.mean(dur):.2f}s")
    print(f"\nCSV: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
