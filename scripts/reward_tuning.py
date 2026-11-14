"""Hafta 7: odul fonksiyonu ayari.

Her odul ayari (app/models/rl/reward.py PRESETS) icin ayni veri seti, adim sayisi ve
seed'lerle bir DQN egitilir; ajanlar odulden bagimsiz olculerle (kapsam, test ve adim
sayisi) karsilastirilir. Karsilastirma, ornek basina ``--episodes`` bolumun ortalamasidir.

    python scripts/reward_tuning.py --dataset TestGenEvalLite
    python scripts/reward_tuning.py --presets coverage shaped --train-seeds 3

Cikti: runs/reward_tuning_<veri_seti>.csv, runs/models/dqn_<veri_seti>_<ayar>_s<seed>.zip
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
from app.models.rl.agent import as_policy, evaluate, summarize, train_dqn  # noqa: E402
from app.models.rl.env import TestGenEnv  # noqa: E402
from app.models.rl.reward import PRESETS  # noqa: E402

METRICS = ("line_coverage", "branch_coverage", "full_coverage", "tests", "steps")


def measure(env: TestGenEnv, samples, policy, episodes: int, seed: int) -> dict:
    """Ornek basina ``episodes`` bolumun ortalamasi. Seed'ler egitimdekilerden ayridir."""
    runs = [summarize(evaluate(env, samples, policy, seed=seed + 10_000 * (k + 1))) for k in range(episodes)]
    return {m: sum(r[m] or 0 for r in runs) / len(runs) for m in METRICS} | {"episodes": runs[0]["episodes"]}


def main() -> None:
    cfg = ConfigManager()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="TestGenEvalLite")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--presets", nargs="+", default=list(PRESETS), choices=list(PRESETS))
    ap.add_argument("--timesteps", type=int, default=cfg.get("rl.total_timesteps"))
    ap.add_argument("--train-seeds", type=int, default=3, help="ayar basina egitim sayisi")
    ap.add_argument("--episodes", type=int, default=5, help="olcumde ornek basina bolum")
    args = ap.parse_args()

    samples = load_dataset(args.dataset, limit=args.limit)
    env = TestGenEnv(samples, seed=0)
    rows = []
    try:
        base = measure(env, samples, None, args.episodes, seed=0)
        rows.append({"reward": "rastgele", "seed": "-"} | base)
        _print(rows[-1])
        for name in args.presets:
            for seed in range(args.train_seeds):
                path = cfg.path("paths.models_dir") / f"dqn_{args.dataset}_{name}_s{seed}"
                result = train_dqn(samples, args.timesteps, seed=seed, save_path=path, reward=name)
                rows.append({"reward": name, "seed": seed}
                            | measure(env, samples, as_policy(result.model), args.episodes, seed=0))
                _print(rows[-1])
    finally:
        env.close()

    out = cfg.path("paths.runs_dir") / f"reward_tuning_{args.dataset}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print(f"\nOzet ({rows[0]['episodes']} ornek x {args.episodes} bolum, {args.train_seeds} egitimin ortalamasi)")
    print(f"  {'odul':10} {'satir':>7} {'dal':>7} {'en kotu/en iyi satir':>22} {'test':>5} {'adim':>5}")
    for name in ["rastgele", *args.presets]:
        group = [r for r in rows if r["reward"] == name]
        mean = {m: sum(r[m] for r in group) / len(group) for m in METRICS}
        lines = [r["line_coverage"] for r in group]
        print(f"  {name:10} {mean['line_coverage']:6.2f}% {mean['branch_coverage']:6.2f}% "
              f"{min(lines):10.2f} / {max(lines):5.2f}    {mean['tests']:5.1f} {mean['steps']:5.1f}")
    print(f"\nCSV: {out.relative_to(ROOT)}")


def _print(row: dict) -> None:
    print(f"  {row['reward']:10} seed={row['seed']} satir={row['line_coverage']:.2f}% "
          f"dal={row['branch_coverage']:.2f}% test={row['tests']:.1f} adim={row['steps']:.1f}", flush=True)


if __name__ == "__main__":
    main()
