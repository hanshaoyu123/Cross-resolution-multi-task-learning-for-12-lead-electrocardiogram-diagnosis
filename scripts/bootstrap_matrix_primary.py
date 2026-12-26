"""Patient-clustered bootstrap for the formal primary model comparisons."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from common import project_path

from crmt_ecg.utils import write_json


CONFIGS = {
    "M1": "main_m1_100_single",
    "M2": "main_m2_500_single",
    "M3": "main_m3_100_multitask",
    "M4": "main_m4_500_multitask",
    "M5": "main_m5_dual_concat",
    "M6": "main_m6_crmt",
}
SEEDS = (42, 2024, 2025, 2026, 2027)
COMPARISONS = {
    "M6_vs_M4": ("M6", "M4"),
    "M6_vs_M5": ("M6", "M5"),
    "M4_vs_M2": ("M4", "M2"),
    "M3_vs_M1": ("M3", "M1"),
    "M4_vs_M3": ("M4", "M3"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=Path("runs/formal"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/formal"))
    parser.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args()


def macro_auroc(y_true: np.ndarray, probability: np.ndarray) -> float:
    values = [
        roc_auc_score(y_true[:, index], probability[:, index])
        for index in range(y_true.shape[1])
    ]
    return float(np.mean(values))


def main() -> int:
    args = parse_args()
    runs_dir = project_path(args.runs_dir)
    output_dir = project_path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    y_true = None
    groups = None
    predictions: dict[str, dict[int, np.ndarray]] = {
        name: {} for name in CONFIGS
    }
    for model_name, directory_name in CONFIGS.items():
        for seed in SEEDS:
            with np.load(
                runs_dir / f"{directory_name}_seed{seed}" / "test" / "predictions.npz"
            ) as prediction:
                if y_true is None:
                    y_true = prediction["y_dx"].copy()
                    groups = prediction["patient_id"].copy()
                else:
                    if not np.array_equal(y_true, prediction["y_dx"]):
                        raise ValueError(f"Label mismatch for {model_name}, seed {seed}")
                    if not np.array_equal(groups, prediction["patient_id"]):
                        raise ValueError(f"Patient order mismatch for {model_name}, seed {seed}")
                predictions[model_name][seed] = prediction["p_dx"].copy()
    assert y_true is not None and groups is not None

    observed = {
        model_name: float(
            np.mean(
                [
                    macro_auroc(y_true, predictions[model_name][seed])
                    for seed in SEEDS
                ]
            )
        )
        for model_name in CONFIGS
    }

    unique_groups = np.unique(groups)
    group_indices = {
        group: np.flatnonzero(groups == group) for group in unique_groups
    }
    rng = np.random.default_rng(20261118)
    bootstrap_values: dict[str, list[float]] = {
        comparison: [] for comparison in COMPARISONS
    }
    for _ in range(args.bootstrap):
        sampled_groups = rng.choice(
            unique_groups, size=len(unique_groups), replace=True
        )
        indices = np.concatenate([group_indices[group] for group in sampled_groups])
        sampled_y = y_true[indices]
        seed_averages = {}
        for model_name in CONFIGS:
            seed_averages[model_name] = float(
                np.mean(
                    [
                        macro_auroc(sampled_y, predictions[model_name][seed][indices])
                        for seed in SEEDS
                    ]
                )
            )
        for comparison, (reference, comparator) in COMPARISONS.items():
            bootstrap_values[comparison].append(
                seed_averages[reference] - seed_averages[comparator]
            )

    rows = []
    for comparison, (reference, comparator) in COMPARISONS.items():
        values = np.asarray(bootstrap_values[comparison])
        difference = observed[reference] - observed[comparator]
        lower_tail = (np.sum(values <= 0) + 1.0) / (len(values) + 1.0)
        upper_tail = (np.sum(values >= 0) + 1.0) / (len(values) + 1.0)
        p_value = min(1.0, 2.0 * min(lower_tail, upper_tail))
        rows.append(
            {
                "comparison": comparison,
                "reference": reference,
                "comparator": comparator,
                "reference_macro_auroc": observed[reference],
                "comparator_macro_auroc": observed[comparator],
                "mean_difference": difference,
                "ci_low": float(np.quantile(values, 0.025)),
                "ci_high": float(np.quantile(values, 0.975)),
                "p_two_sided": float(p_value),
                "bootstrap_samples": args.bootstrap,
                "seeds": len(SEEDS),
            }
        )
    frame = pd.DataFrame(rows)
    frame.to_csv(output_dir / "bootstrap_primary_macro_auroc.csv", index=False)
    write_json(
        output_dir / "bootstrap_primary_macro_auroc.json",
        {
            "method": (
                "Patient-clustered bootstrap of five-seed average macro AUROC; "
                "the same patient resample is used across seeds and models."
            ),
            "results": rows,
        },
    )
    print(frame.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
