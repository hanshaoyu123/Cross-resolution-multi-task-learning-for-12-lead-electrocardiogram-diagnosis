#!/usr/bin/env python
"""Audit processed PTB-XL arrays without modifying them."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import resample_poly


def percentile_summary(values: np.ndarray) -> dict[str, float]:
    return {
        "p05": float(np.percentile(values, 5)),
        "p50": float(np.percentile(values, 50)),
        "p95": float(np.percentile(values, 95)),
        "p99": float(np.percentile(values, 99)),
        "max": float(np.max(values)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed-dir", type=Path, default=Path("processed"))
    parser.add_argument("--paired-samples", type=int, default=500)
    parser.add_argument("--physical-samples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261118)
    args = parser.parse_args()

    signal_100 = np.load(
        args.processed_dir / "signals_100hz_mV.npy", mmap_mode="r"
    )
    signal_500 = np.load(
        args.processed_dir / "signals_500hz_mV.npy", mmap_mode="r"
    )
    metadata = pd.read_csv(args.processed_dir / "metadata_clean.csv", index_col="ecg_id")
    if len(signal_100) != len(signal_500) or len(metadata) != len(signal_100):
        raise ValueError("Processed array and metadata lengths are inconsistent")

    rng = np.random.default_rng(args.seed)
    paired_indices = np.sort(
        rng.choice(len(metadata), size=min(args.paired_samples, len(metadata)), replace=False)
    )
    physical_indices = np.sort(
        rng.choice(
            len(metadata), size=min(args.physical_samples, len(metadata)), replace=False
        )
    )

    correlations: list[float] = []
    rmses: list[float] = []
    maximum_differences: list[np.ndarray] = []
    bad_pair_ids: list[int] = []
    for index in paired_indices:
        native_100 = np.asarray(signal_100[index])
        downsampled_500 = resample_poly(
            np.asarray(signal_500[index]), up=1, down=5, axis=0
        )
        correlation = float(
            np.corrcoef(native_100.ravel(), downsampled_500.ravel())[0, 1]
        )
        rmse = float(np.sqrt(np.mean(np.square(native_100 - downsampled_500))))
        correlations.append(correlation)
        rmses.append(rmse)
        maximum_differences.append(
            np.max(np.abs(native_100 - downsampled_500), axis=0)
        )
        if rmse > 0.15:
            bad_pair_ids.append(int(metadata.index[index]))

    maximum_difference_array = np.vstack(maximum_differences)
    max_100: list[float] = []
    max_500: list[float] = []
    lead_std_100: list[float] = []
    lead_std_500: list[float] = []
    lead_law_residuals: list[np.ndarray] = []
    for index in physical_indices:
        native_100 = np.asarray(signal_100[index], dtype=np.float64)
        native_500 = np.asarray(signal_500[index], dtype=np.float64)
        max_100.append(float(np.max(np.abs(native_100))))
        max_500.append(float(np.max(np.abs(native_500))))
        lead_std_100.append(float(np.median(np.std(native_100, axis=0))))
        lead_std_500.append(float(np.median(np.std(native_500, axis=0))))

        # Einthoven and Goldberger equations; zero residual is expected for
        # internally consistent limb leads.
        residuals = np.column_stack(
            (
                native_500[:, 1] - native_500[:, 0] - native_500[:, 2],
                native_500[:, 3] + (native_500[:, 0] + native_500[:, 1]) / 2.0,
                native_500[:, 4] - (native_500[:, 0] - native_500[:, 1] / 2.0),
                native_500[:, 5] - (native_500[:, 1] - native_500[:, 0] / 2.0),
            )
        )
        lead_law_residuals.append(
            np.sqrt(np.mean(np.square(residuals), axis=0))
        )

    lead_law_array = np.vstack(lead_law_residuals)
    audit = {
        "n_records": int(len(metadata)),
        "paired_resolution_audit": {
            "method": "500 Hz -> 100 Hz with scipy.signal.resample_poly(up=1, down=5)",
            "n_sampled_records": int(len(paired_indices)),
            "pooled_channel_correlation": percentile_summary(np.asarray(correlations)),
            "record_rmse_mV": percentile_summary(np.asarray(rmses)),
            "records_rmse_gt_0_15_mV": len(bad_pair_ids),
            "record_ids_rmse_gt_0_15_mV": bad_pair_ids,
            "per_lead_max_abs_difference_mV": {
                "median": np.median(maximum_difference_array, axis=0).tolist(),
                "p95": np.percentile(maximum_difference_array, 95, axis=0).tolist(),
            },
        },
        "physical_signal_audit": {
            "n_sampled_records": int(len(physical_indices)),
            "record_max_abs_100hz_mV": percentile_summary(np.asarray(max_100)),
            "record_max_abs_500hz_mV": percentile_summary(np.asarray(max_500)),
            "median_lead_std_100hz_mV": percentile_summary(np.asarray(lead_std_100)),
            "median_lead_std_500hz_mV": percentile_summary(np.asarray(lead_std_500)),
        },
        "limb_lead_consistency_500hz": {
            "equations": [
                "III - (II - I)",
                "aVR + (I + II) / 2",
                "aVL - (I - II / 2)",
                "aVF - (II - I / 2)",
            ],
            "residual_rms_mV_p50": np.median(lead_law_array, axis=0).tolist(),
            "residual_rms_mV_p95": np.percentile(lead_law_array, 95, axis=0).tolist(),
            "fraction_residual_gt_0_05_mV": np.mean(lead_law_array > 0.05, axis=0).tolist(),
            "fraction_residual_gt_0_10_mV": np.mean(lead_law_array > 0.10, axis=0).tolist(),
        },
        "random_seed": args.seed,
    }
    output_path = args.processed_dir / "signal_audit.json"
    output_path.write_text(
        json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
