"""Record-level bootstrap comparison of M4 and M6 on external data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from common import project_path


SEEDS = (42, 2024, 2025, 2026, 2027)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--external-dir",
        type=Path,
        default=Path("external/chapman_shaoxing"),
    )
    parser.add_argument("--bootstrap", type=int, default=2000)
    return parser.parse_args()


def macro_auroc(y_true: np.ndarray, probability: np.ndarray) -> float:
    return float(
        np.mean(
            [
                roc_auc_score(y_true[:, index], probability[:, index])
                for index in range(y_true.shape[1])
            ]
        )
    )


def main() -> int:
    args = parse_args()
    external_dir = project_path(args.external_dir)
    results_dir = external_dir / "results"
    split = pd.read_csv(external_dir / "processed" / "splits" / "test.csv")
    strict_mask = split["strict_mappable"].eq(1).to_numpy()
    y_true = None
    predictions = {"M4": {}, "M6": {}}
    for model in predictions:
        for seed in SEEDS:
            with np.load(results_dir / f"{model}_seed{seed}" / "predictions.npz") as data:
                if y_true is None:
                    y_true = data["y_dx"].copy()
                elif not np.array_equal(y_true, data["y_dx"]):
                    raise ValueError("External labels differ across predictions")
                predictions[model][seed] = data["p_dx"].copy()
    assert y_true is not None

    scopes = {
        "all_5class": np.arange(len(y_true)),
        "pathology_4class": np.arange(len(y_true)),
        "strict_mappable_5class": np.flatnonzero(strict_mask),
        "strict_mappable_pathology_4class": np.flatnonzero(strict_mask),
    }
    class_indices = {
        "all_5class": list(range(5)),
        "pathology_4class": [1, 2, 3, 4],
        "strict_mappable_5class": list(range(5)),
        "strict_mappable_pathology_4class": [1, 2, 3, 4],
    }
    rng = np.random.default_rng(20261119)
    bootstrap = {scope: [] for scope in scopes}
    indices = np.arange(len(y_true))
    for _ in range(args.bootstrap):
        for scope, scope_indices in scopes.items():
            sampled = rng.choice(
                np.arange(len(scope_indices)),
                size=len(scope_indices),
                replace=True,
            )
            selected = scope_indices[sampled]
            columns = class_indices[scope]
            y_scope = y_true[selected][:, columns]
            seed_metrics = {}
            for model in predictions:
                seed_metrics[model] = np.mean(
                    [
                        macro_auroc(
                            y_scope,
                            predictions[model][seed][selected][:, columns],
                        )
                        for seed in SEEDS
                    ]
                )
            bootstrap[scope].append(float(seed_metrics["M4"] - seed_metrics["M6"]))

    rows = []
    for scope, scope_indices in scopes.items():
        columns = class_indices[scope]
        values = np.asarray(bootstrap[scope])
        m4 = np.mean(
            [
                macro_auroc(y_true[scope_indices][:, columns], predictions["M4"][seed][scope_indices][:, columns])
                for seed in SEEDS
            ]
        )
        m6 = np.mean(
            [
                macro_auroc(y_true[scope_indices][:, columns], predictions["M6"][seed][scope_indices][:, columns])
                for seed in SEEDS
            ]
        )
        rows.append(
            {
                "scope": scope,
                "n_records": len(scope_indices),
                "m4_macro_auroc": float(m4),
                "m6_macro_auroc": float(m6),
                "difference_m4_minus_m6": float(m4 - m6),
                "ci_low": float(np.quantile(values, 0.025)),
                "ci_high": float(np.quantile(values, 0.975)),
                "method": "record-level bootstrap; patient IDs unavailable",
                "bootstrap_samples": args.bootstrap,
            }
        )
    frame = pd.DataFrame(rows)
    frame.to_csv(results_dir / "external_model_comparison.csv", index=False)
    (results_dir / "external_model_comparison.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8"
    )
    print(frame.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
