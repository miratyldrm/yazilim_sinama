"""Hafta 7 (US3): egitilmis ajanla test uretir ve cover rate'i TestRunner ile olcer.

Her ornek icin bir bolum oynatilir, uretilen testler pytest + coverage.py ile ayri
surecte calistirilir (arayuzde ve raporda kullanilan olcum). ``--random`` ayni islemi
rastgele politika ile de yapar.

    python scripts/rl_evaluate.py --model runs/models/dqn_TestGenEvalLite.zip --dataset HumanEval
    python scripts/rl_evaluate.py --model ... --dataset HumanEval --limit 20 --mutation --random

Cikti: runs/rl_<veri_seti>.csv, runs/generated/<veri_seti>/<politika>/test_<ornek>.py
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import ConfigManager  # noqa: E402
from app.models.data_loader import load_dataset  # noqa: E402
from app.models.rl.agent import as_policy, generate_for_dataset, load_agent  # noqa: E402
from app.models.rl.env import TestGenEnv  # noqa: E402
from app.models.test_runner import TestRunner, aggregate  # noqa: E402


def main() -> None:
    cfg = ConfigManager()
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="train_dqn ile kaydedilen .zip")
    ap.add_argument("--dataset", default="HumanEval")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--seed", type=int, default=cfg.get("rl.seed"))
    ap.add_argument("--random", action="store_true", help="rastgele politika ile de olc")
    ap.add_argument("--mutation", action="store_true", help="mutation score da olculsun (yavas)")
    args = ap.parse_args()

    samples = load_dataset(args.dataset, limit=args.limit)
    policies = [("dqn", as_policy(load_agent(args.model)))]
    if args.random:
        policies.append(("rastgele", None))
    runner = TestRunner(mutation=args.mutation)
    env = TestGenEnv(samples, seed=args.seed)
    rows, summary = [], {}
    try:
        for label, policy in policies:
            out_dir = cfg.path("paths.runs_dir") / "generated" / args.dataset / label
            out_dir.mkdir(parents=True, exist_ok=True)

            def save(g, label=label, out_dir=out_dir) -> None:
                name = g.sample_id.split("/")[-1].replace("-", "_")
                (out_dir / f"test_{name}.py").write_text(g.tests_code, encoding="utf-8")
                rows.append({"policy": label, "id": g.sample_id, "steps": g.episode.steps,
                             "dropped": g.dropped} | g.run.summary())
                print(f"{g.sample_id:44} {label:8} test={g.run.passed}/{g.run.total} "
                      f"satir={_num(g.run.line_coverage)}% dal={_num(g.run.branch_coverage)}%"
                      + (f" mut={_num(g.run.mutation_score)}%" if args.mutation else ""), flush=True)

            results = generate_for_dataset(env, samples, policy, args.seed, runner, on_result=save)
            summary[label] = (results, aggregate([g.run for g in results]))
    finally:
        env.close()

    out = cfg.path("paths.runs_dir") / f"rl_{args.dataset}.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print(f"\nOzet: {args.dataset}, {len(samples)} ornekten {len(env.unusable)} tanesi kullanilamadi")
    for label, (results, a) in summary.items():
        n = len(results)
        print(f"  {label:8} n={n} derleme={100 * a['compile_rate']:.0f}% "
              f"satir={_num(a['line_coverage'])}% dal={_num(a['branch_coverage'])}% "
              f"tam={sum((g.run.line_coverage or 0) >= 100 for g in results)} "
              f"test={sum(g.run.total for g in results) / n:.1f} "
              f"gecen={100 * (a['pass_rate'] or 0):.0f}% "
              f"adim={sum(g.episode.steps for g in results) / n:.1f} "
              f"cikarilan={sum(g.dropped for g in results)}"
              + (f" mutation={_num(a['mutation_score'])}%" if args.mutation else ""))
    print(f"\nCSV: {out.relative_to(ROOT)}")


def _num(value: float | None, fmt: str = "5.1f") -> str:
    return "-" if value is None else format(value, fmt)


if __name__ == "__main__":
    main()
