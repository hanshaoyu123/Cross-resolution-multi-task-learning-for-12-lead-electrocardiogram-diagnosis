#!/usr/bin/env python
"""Run patient-clustered bootstrap comparisons for matched random seeds."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from common import project_path

from crmt_ecg.metrics import bootstrap_model_difference


PAIRS = {
    "m6_vs_m4": ("main_m6_crmt", "main_m4_500_multitask"),
    "m6_vs_m5": ("main_m6_crmt", "main_m5_dual_concat"),
    "m4_vs_m2": ("main_m4_500_multitask", "main_m2_500_single"),
    "m3_vs_m1": ("main_m3_100_multitask", "main_m1_100_single"),
    "m4_vs_m3": ("main_m4_500_multitask", "main_m3_100_multitask"),
}
SEEDS = (42, 2024, 2025, 2026, 2027)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=Path("runs/formal"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/formal"))
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--metric", choices=("macro_auroc", "macro_auprc"), default="macro_auroc")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    runs_dir = project_path(args.runs_dir)
    output_dir = project_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for comparison, (first_name, second_name) in PAIRS.items():
        for seed in SEEDS:
            first = np.load(runs_dir / f"{first_name}_seed{seed}" / "test" / "predictions.npz")
            second = np.load(runs_dir / f"{second_name}_seed{seed}" / "test" / "predictions.npz")
            if not np.array_equal(first["ecg_id"], second["ecg_id"]):
                raise ValueError(f"ECG order mismatch for {comparison}, seed {seed}")
            result = bootstrap_model_difference(
                first["y_dx"],
                first["p_dx"],
                second["p_dx"],
                first["patient_id"],
                first["thresholds"],
                second["thresholds"],
                metric=args.metric,
                n_bootstrap=args.bootstrap,
                seed=seed,
            )
            rows.append(
                {
                    "comparison": comparison,
                    "reference": first_name,
                    "comparator": second_name,
                    "seed": seed,
                    "metric": args.metric,
                    **result,
                }
            )
            print(
                f"{comparison} seed={seed}: "
                f"delta={result['difference']:.4f} "
                f"CI=({result['ci_low']:.4f}, {result['ci_high']:.4f})"
            )
    frame = pd.DataFrame(rows)
    frame.to_csv(output_dir / f"bootstrap_{args.metric}.csv", index=False)
    aggregate = (
        frame.groupby("comparison")[["difference", "ci_low", "ci_high", "p_two_sided"]]
        .agg(["mean", "std"])
        .reset_index()
    )
    aggregate.columns = [
        "_".join(value for value in column if value)
        for column in aggregate.columns.to_flat_index()
    ]
    aggregate.to_csv(output_dir / f"bootstrap_{args.metric}_summary.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

