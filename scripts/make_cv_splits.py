#!/usr/bin/env python
"""Create patient-disjoint 10-fold splits from the official PTB-XL folds."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from common import project_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed-dir", type=Path, default=Path("processed"))
    parser.add_argument("--output-dir", type=Path, default=Path("processed/splits_cv"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    processed_dir = project_path(args.processed_dir)
    output_dir = project_path(args.output_dir)
    metadata = pd.read_csv(processed_dir / "metadata_clean.csv", index_col="ecg_id")
    labels = pd.read_csv(
        processed_dir / "labels_diagnostic.csv", index_col="ecg_id"
    )
    eligible = labels.index[labels["eligible_main"].eq(1)]
    classes = ["NORM", "MI", "STTC", "CD", "HYP"]
    for test_fold in range(1, 11):
        val_fold = test_fold % 10 + 1
        fold_dir = output_dir / f"fold_{test_fold:02d}"
        fold_dir.mkdir(parents=True, exist_ok=True)
        for split_name, selected_folds in (
            ("test", {test_fold}),
            ("val", {val_fold}),
            (
                "train",
                set(range(1, 11)) - {test_fold, val_fold},
            ),
        ):
            ids = metadata.loc[eligible].index[
                metadata.loc[eligible, "strat_fold"].isin(selected_folds)
            ]
            frame = metadata.loc[ids, [
                "patient_id",
                "signal_row",
                "strat_fold",
                "split",
                "age_model",
                "sex",
                "quality_issue_any",
            ]].join(labels.loc[ids, [f"dx_{name}" for name in classes]])
            frame.insert(0, "ecg_id", frame.index.astype(np.int64))
            frame.insert(1, "split_position", np.arange(len(frame), dtype=np.int64))
            frame.to_csv(fold_dir / f"{split_name}.csv", index=False)
    print(f"Wrote 30 CSV files to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

