"""Hafta 6: TestGenEnv uzerinde ilk DQN egitimi.

Egitim sonunda ajan (acgozlu politika) ayni orneklerde ve istenirse baska bir veri
setinde rastgele politika ile karsilastirilir.

    python scripts/train_dqn.py --dataset TestGenEvalLite --timesteps 20000
    python scripts/train_dqn.py --dataset TestGenEvalLite --eval-dataset HumanEval

Cikti: runs/models/dqn_<veri_seti>.zip, runs/train_<veri_seti>.csv (bolum gecmisi).
"""
from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import ConfigManager  # noqa: E402
from app.models.data_loader import load_dataset  # noqa: E402
from app.models.rl.agent import as_policy, evaluate, summarize, train_dqn  # noqa: E402
from app.models.rl.env import TestGenEnv  # noqa: E402


def main() -> None:
    cfg = ConfigManager()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="TestGenEvalLite")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--timesteps", type=int, default=cfg.get("rl.total_timesteps"))
    ap.add_argument("--seed", type=int, default=cfg.get("rl.seed"))
    ap.add_argument("--eval-dataset", default=None, help="egitimde gorulmeyen veri seti")
    ap.add_argument("--eval-limit", type=int, default=None)
    args = ap.parse_args()

    samples = load_dataset(args.dataset, limit=args.limit)
    model_path = cfg.path("paths.models_dir") / f"dqn_{args.dataset}"
    window: list[float] = []

    def on_episode(log) -> None:
        window.append(log.reward)
        if len(window) % 100 == 0:
            last = window[-100:]
            print(f"  bolum {len(window):5d}  son 100 ort. odul {sum(last) / len(last):+.3f}")

    print(f"Egitim: {args.dataset}, {args.timesteps} adim")
    result = train_dqn(samples, args.timesteps, seed=args.seed, save_path=model_path,
                       on_episode=on_episode)
    print(f"{result.timesteps} adim, {len(result.history)} bolum, {result.duration:.0f} sn "
          f"-> {result.path.relative_to(ROOT)}")

    history = cfg.path("paths.runs_dir") / f"train_{args.dataset}.csv"
    with history.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(result.history[0])))
        w.writeheader()
        w.writerows(asdict(e) for e in result.history)

    print("\nDegerlendirme (ornek basina bir bolum)")
    sets = [(args.dataset, samples)]
    if args.eval_dataset:
        sets.append((args.eval_dataset, load_dataset(args.eval_dataset, limit=args.eval_limit)))
    for name, data in sets:
        env = TestGenEnv(data, seed=args.seed)
        try:
            for label, policy in (("rastgele", None), ("DQN", as_policy(result.model))):
                s = summarize(evaluate(env, data, policy, seed=args.seed))
                print(f"  {name:16} {label:9} n={s['episodes']:3d} satir={s['line_coverage']:5.1f}% "
                      f"dal={_num(s['branch_coverage'])}% tam={s['full_coverage']:3d} "
                      f"test={s['tests']:.1f} adim={s['steps']:.1f} odul={s['reward']:+.3f}")
        finally:
            env.close()
    print(f"\nCSV: {history.relative_to(ROOT)}")


def _num(value: float | None, fmt: str = "5.1f") -> str:
    return "-" if value is None else format(value, fmt)


if __name__ == "__main__":
    main()
