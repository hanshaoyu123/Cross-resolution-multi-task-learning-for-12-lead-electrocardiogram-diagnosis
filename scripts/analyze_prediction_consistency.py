#!/usr/bin/env python
"""Quantify agreement between fused and branch-only predictions."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from common import project_path

from crmt_ecg.utils import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fused", required=True, type=Path)
    parser.add_argument("--branch", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args()


def _js_divergence(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    epsilon = 1e-7
    first = np.clip(first, epsilon, 1.0 - epsilon)
    second = np.clip(second, epsilon, 1.0 - epsilon)
    midpoint = 0.5 * (first + second)

    def kl(p: np.ndarray, q: np.ndarray) -> np.ndarray:
        return p * np.log(p / q) + (1.0 - p) * np.log((1.0 - p) / (1.0 - q))

    return 0.5 * kl(first, midpoint) + 0.5 * kl(second, midpoint)


def main() -> int:
    args = parse_args()
    fused = np.load(project_path(args.fused))
    branch = np.load(project_path(args.branch))
    if not np.array_equal(fused["ecg_id"], branch["ecg_id"]):
        raise ValueError("Prediction files must contain identical ECG order")
    fused_probability = fused["p_dx"]
    branch_probability = branch["p_dx"]
    fused_prediction = fused_probability >= fused["thresholds"][None, :]
    branch_prediction = branch_probability >= branch["thresholds"][None, :]
    js = _js_divergence(fused_probability, branch_probability)
    output = {
        "pearson": np.corrcoef(
            fused_probability.ravel(), branch_probability.ravel()
        )[0, 1],
        "mean_absolute_difference": np.mean(
            np.abs(fused_probability - branch_probability)
        ),
        "threshold_flip_rate": np.mean(fused_prediction != branch_prediction),
        "per_class_pearson": [
            np.corrcoef(
                fused_probability[:, index], branch_probability[:, index]
            )[0, 1]
            for index in range(fused_probability.shape[1])
        ],
        "per_class_threshold_flip_rate": np.mean(
            fused_prediction != branch_prediction, axis=0
        ).tolist(),
        "jensen_shannon_mean": float(np.mean(js)),
        "jensen_shannon_per_class": np.mean(js, axis=0).tolist(),
    }
    write_json(project_path(args.output), output)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

