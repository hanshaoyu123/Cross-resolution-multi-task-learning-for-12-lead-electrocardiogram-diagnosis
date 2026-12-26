#!/usr/bin/env python
"""Compare two saved prediction files with patient-clustered bootstrap."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from common import project_path

from crmt_ecg.metrics import bootstrap_model_difference
from crmt_ecg.utils import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--a", required=True, type=Path)
    parser.add_argument("--b", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--metric", default="macro_auroc")
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    a = np.load(project_path(args.a))
    b = np.load(project_path(args.b))
    if not np.array_equal(a["ecg_id"], b["ecg_id"]):
        raise ValueError("Prediction files must contain identical ECG order")
    if not np.array_equal(a["y_dx"], b["y_dx"]):
        raise ValueError("Prediction files contain different labels")
    result = bootstrap_model_difference(
        a["y_dx"],
        a["p_dx"],
        b["p_dx"],
        a["patient_id"],
        a["thresholds"],
        b["thresholds"],
        metric=args.metric,
        n_bootstrap=args.bootstrap,
        seed=args.seed,
    )
    result["metric"] = args.metric
    write_json(project_path(args.output), result)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

