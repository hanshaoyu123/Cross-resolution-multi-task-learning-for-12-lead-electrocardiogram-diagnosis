#!/usr/bin/env python
"""Precompute PTB-XL arrays after a 0.5-40 Hz zero-phase Butterworth filter."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import butter, sosfiltfilt


LEADS = ("I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6")
SAMPLING_RATES = (100, 500)
FILES = {
    100: "signals_100hz_mV.npy",
    500: "signals_500hz_mV.npy",
}
OUTPUT_FILES = {
    100: "signals_100hz_mV.npy",
    500: "signals_500hz_mV.npy",
}
NORMALIZATION_FILES = {
    100: "normalization_100hz.csv",
    500: "normalization_500hz.csv",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed-dir", type=Path, default=Path("processed"))
    parser.add_argument("--output-dir", type=Path, default=Path("processed_bp40"))
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    processed_dir = args.processed_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    destinations = {
        rate: output_dir / OUTPUT_FILES[rate] for rate in SAMPLING_RATES
    }
    if any(path.exists() for path in destinations.values()) and not args.overwrite:
        raise FileExistsError("Output arrays exist; pass --overwrite to rebuild")

    metadata = pd.read_csv(processed_dir / "metadata_clean.csv", index_col="ecg_id")
    labels = pd.read_csv(
        processed_dir / "labels_diagnostic.csv", index_col="ecg_id"
    )
    eligible = set(
        labels.index[labels["eligible_main"].eq(1)].astype(int).tolist()
    )
    train_position = {
        position
        for position, (ecg_id, split) in enumerate(
            zip(metadata.index, metadata["split"])
        )
        if int(ecg_id) in eligible and split == "train"
    }

    source_arrays = {
        rate: np.load(processed_dir / FILES[rate], mmap_mode="r")
        for rate in SAMPLING_RATES
    }
    for rate, source in source_arrays.items():
        expected = (21799, 1000 if rate == 100 else 5000, 12)
        if source.shape != expected:
            raise ValueError(f"{rate} Hz source shape {source.shape}, expected {expected}")

    outputs = {
        rate: np.lib.format.open_memmap(
            destinations[rate],
            mode="w+",
            dtype=np.float32,
            shape=source_arrays[rate].shape,
        )
        for rate in SAMPLING_RATES
    }
    filters = {
        rate: butter(
            4,
            [0.5, 40.0],
            btype="bandpass",
            fs=rate,
            output="sos",
        )
        for rate in SAMPLING_RATES
    }
    channel_sum = {
        rate: np.zeros(12, dtype=np.float64) for rate in SAMPLING_RATES
    }
    channel_sum_squares = {
        rate: np.zeros(12, dtype=np.float64) for rate in SAMPLING_RATES
    }

    n_records = len(metadata)
    for position in range(n_records):
        for rate in SAMPLING_RATES:
            filtered = sosfiltfilt(
                filters[rate],
                np.asarray(source_arrays[rate][position], dtype=np.float32),
                axis=0,
            ).astype(np.float32)
            outputs[rate][position] = filtered
            if position in train_position:
                channel_sum[rate] += filtered.sum(axis=0, dtype=np.float64)
                channel_sum_squares[rate] += np.square(
                    filtered, dtype=np.float64
                ).sum(axis=0)
        if (position + 1) % 2000 == 0 or position + 1 == n_records:
            print(f"filtered {position + 1}/{n_records} records", flush=True)

    for array in outputs.values():
        array.flush()
    del outputs
    n_train_samples = len(train_position) * 1000
    for rate in SAMPLING_RATES:
        count = n_train_samples * (rate // 100)
        mean = channel_sum[rate] / count
        variance = channel_sum_squares[rate] / count - np.square(mean)
        std = np.sqrt(np.maximum(variance, 0.0))
        pd.DataFrame(
            {
                "lead": LEADS,
                "mean_mV": mean,
                "std_mV": std,
            }
        ).to_csv(output_dir / NORMALIZATION_FILES[rate], index=False)

    report = {
        "filter": "4th-order Butterworth SOS, 0.5-40 Hz, zero-phase sosfiltfilt",
        "n_records": n_records,
        "n_training_records": len(train_position),
        "sampling_rates": list(SAMPLING_RATES),
        "arrays": {
            str(rate): {
                "path": str(destinations[rate]),
                "shape": list(source_arrays[rate].shape),
                "dtype": "float32",
            }
            for rate in SAMPLING_RATES
        },
        "python": sys.version,
        "platform": platform.platform(),
    }
    (output_dir / "preprocessing_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Wrote common-bandwidth cache to {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
