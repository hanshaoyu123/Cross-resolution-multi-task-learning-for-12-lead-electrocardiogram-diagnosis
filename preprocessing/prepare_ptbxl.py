#!/usr/bin/env python
"""Reproducible preprocessing for the PTB-XL cross-resolution study.

The script intentionally implements the small subset of the WFDB format used
by PTB-XL instead of depending on an external WFDB reader. It validates every
record header, stores physical-unit signals in NumPy arrays, constructs
hierarchical labels, and preserves the official patient-wise folds.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import platform
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


LEADS = ("I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6")
DIAGNOSTIC_CLASSES = ("NORM", "MI", "STTC", "CD", "HYP")
FOLD_TO_SPLIT = {**{fold: "train" for fold in range(1, 9)}, 9: "val", 10: "test"}
SPLIT_ORDER = ("train", "val", "test")
EXPECTED_SAMPLES = {100: 1000, 500: 5000}
GAIN_RE = re.compile(r"^(?P<gain>[0-9.]+)(?:\((?P<baseline>-?[0-9.]+)\))?/(?P<unit>\S+)$")
TEMPORAL_CUTOFFS = (
    pd.Timestamp("1997-01-01"),
    pd.Timestamp("1999-01-01"),
)


@dataclass(frozen=True)
class HeaderInfo:
    record_name: str
    n_channels: int
    sampling_rate: int
    n_samples: int
    leads: tuple[str, ...]
    gains: tuple[float, ...]
    baselines: tuple[float, ...]
    units: tuple[str, ...]
    data_file: str


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def parse_scp_codes(value: object) -> dict[str, float]:
    if pd.isna(value):
        return {}
    parsed = ast.literal_eval(str(value))
    if not isinstance(parsed, dict):
        raise ValueError(f"scp_codes is not a dictionary: {value!r}")
    return {str(code): float(confidence) for code, confidence in parsed.items()}


def ordered_subset(values: Iterable[str], allowed: Iterable[str]) -> list[str]:
    value_set = set(values)
    return [item for item in allowed if item in value_set]


def parse_header(path: Path, sampling_rate: int) -> HeaderInfo:
    lines = [line.strip() for line in path.read_text(encoding="ascii").splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError(f"Malformed WFDB header: {path}")

    first = lines[0].split()
    if len(first) != 4:
        raise ValueError(f"Unexpected WFDB record line in {path}: {lines[0]}")
    record_name, n_channels_text, fs_text, n_samples_text = first
    n_channels, fs, n_samples = int(n_channels_text), int(fs_text), int(n_samples_text)
    if n_channels != len(LEADS):
        raise ValueError(f"{path}: expected {len(LEADS)} channels, found {n_channels}")
    if fs != sampling_rate:
        raise ValueError(f"{path}: expected {sampling_rate} Hz, found {fs} Hz")
    if n_samples != EXPECTED_SAMPLES[sampling_rate]:
        raise ValueError(f"{path}: unexpected sample count {n_samples}")
    if len(lines) < 1 + n_channels:
        raise ValueError(f"{path}: expected {n_channels} signal specification lines")

    data_files: list[str] = []
    gains: list[float] = []
    baselines: list[float] = []
    units: list[str] = []
    leads: list[str] = []
    for channel_index in range(n_channels):
        parts = lines[1 + channel_index].split()
        if len(parts) < 5:
            raise ValueError(f"{path}: malformed channel line: {lines[1 + channel_index]}")
        if parts[1] != "16":
            raise ValueError(f"{path}: only WFDB format 16 is supported, found {parts[1]}")
        match = GAIN_RE.match(parts[2])
        if match is None:
            raise ValueError(f"{path}: malformed gain specification {parts[2]!r}")
        gain = float(match.group("gain"))
        baseline = float(match.group("baseline") or 0.0)
        if gain <= 0:
            raise ValueError(f"{path}: non-positive gain {gain}")
        data_files.append(parts[0])
        gains.append(gain)
        baselines.append(baseline)
        units.append(match.group("unit"))
        leads.append(parts[-1].upper())

    if tuple(leads) != LEADS:
        raise ValueError(f"{path}: unexpected lead order {tuple(leads)}")
    if len(set(data_files)) != 1:
        raise ValueError(f"{path}: PTB-XL records must use one interleaved data file")
    if any(unit != "mV" for unit in units):
        raise ValueError(f"{path}: expected mV units, found {sorted(set(units))}")

    return HeaderInfo(
        record_name=record_name,
        n_channels=n_channels,
        sampling_rate=fs,
        n_samples=n_samples,
        leads=tuple(leads),
        gains=tuple(gains),
        baselines=tuple(baselines),
        units=tuple(units),
        data_file=data_files[0],
    )


def read_record(data_dir: Path, relative_stem: str, sampling_rate: int) -> tuple[np.ndarray, HeaderInfo]:
    header_path = data_dir / f"{relative_stem}.hea"
    header = parse_header(header_path, sampling_rate)
    data_path = header_path.parent / header.data_file
    expected_values = header.n_samples * header.n_channels
    expected_bytes = expected_values * np.dtype("<i2").itemsize

    actual_bytes = data_path.stat().st_size
    if actual_bytes != expected_bytes:
        raise ValueError(
            f"{data_path}: expected {expected_bytes} bytes from header, found {actual_bytes}"
        )
    raw = np.fromfile(data_path, dtype="<i2")
    if raw.size != expected_values:
        raise ValueError(f"{data_path}: decoded {raw.size} values, expected {expected_values}")

    raw = raw.reshape(header.n_samples, header.n_channels)
    gain = np.asarray(header.gains, dtype=np.float32)
    baseline = np.asarray(header.baselines, dtype=np.float32)
    signal = (raw.astype(np.float32) - baseline) / gain
    if not np.isfinite(signal).all():
        raise ValueError(f"{data_path}: non-finite values after physical-unit conversion")
    return signal, header


def build_labels(
    metadata: pd.DataFrame,
    scp_statements: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, object]]:
    diagnostic_map = scp_statements[scp_statements["diagnostic"].eq(1)].copy()
    subclass_names = sorted(
        diagnostic_map["diagnostic_subclass"].dropna().astype(str).unique().tolist()
    )
    rhythm_codes = scp_statements.index[scp_statements["rhythm"].eq(1)].tolist()
    form_codes = scp_statements.index[scp_statements["form"].eq(1)].tolist()

    rows: list[dict[str, object]] = []
    rhythm_rows: list[dict[str, object]] = []
    form_rows: list[dict[str, object]] = []
    for ecg_id, row in metadata.iterrows():
        scp = parse_scp_codes(row["scp_codes"])

        diagnostic_codes = {code: value for code, value in scp.items() if code in diagnostic_map.index}
        superclasses = ordered_subset(
            (
                str(diagnostic_map.loc[code, "diagnostic_class"])
                for code in diagnostic_codes
                if pd.notna(diagnostic_map.loc[code, "diagnostic_class"])
            ),
            DIAGNOSTIC_CLASSES,
        )
        high_confidence = {
            code: value for code, value in diagnostic_codes.items() if value >= 50.0
        }
        high_confidence_superclasses = ordered_subset(
            (
                str(diagnostic_map.loc[code, "diagnostic_class"])
                for code in high_confidence
                if pd.notna(diagnostic_map.loc[code, "diagnostic_class"])
            ),
            DIAGNOSTIC_CLASSES,
        )
        subclasses = ordered_subset(
            (
                str(diagnostic_map.loc[code, "diagnostic_subclass"])
                for code in diagnostic_codes
                if pd.notna(diagnostic_map.loc[code, "diagnostic_subclass"])
            ),
            subclass_names,
        )

        label_row: dict[str, object] = {
            "ecg_id": int(ecg_id),
            "signal_row": int(metadata.index.get_loc(ecg_id)),
            "split": FOLD_TO_SPLIT[int(row["strat_fold"])],
            "diagnostic_superclass_json": json.dumps(superclasses, ensure_ascii=True),
            "diagnostic_subclass_json": json.dumps(subclasses, ensure_ascii=True),
            "high_confidence_superclass_json": json.dumps(
                high_confidence_superclasses, ensure_ascii=True
            ),
            "diagnostic_scp_codes_json": json.dumps(
                diagnostic_codes, sort_keys=True, ensure_ascii=True
            ),
            "label_count_dx": len(superclasses),
            "eligible_main": int(len(superclasses) > 0),
        }
        for diagnostic_class in DIAGNOSTIC_CLASSES:
            label_row[f"dx_{diagnostic_class}"] = int(diagnostic_class in superclasses)
            label_row[f"dx_hc_{diagnostic_class}"] = int(
                diagnostic_class in high_confidence_superclasses
            )
        for subclass in subclass_names:
            label_row[f"sub_{subclass}"] = int(subclass in subclasses)
        rows.append(label_row)

        rhythm_row: dict[str, object] = {"ecg_id": int(ecg_id)}
        selected_rhythm = [code for code in scp if code in set(rhythm_codes)]
        rhythm_row["rhythm_codes_json"] = json.dumps(
            selected_rhythm, ensure_ascii=True
        )
        for code in rhythm_codes:
            rhythm_row[f"rhythm_{code}"] = int(code in scp)
        rhythm_row["rhythm_label_count"] = len(selected_rhythm)
        rhythm_rows.append(rhythm_row)

        form_row: dict[str, object] = {"ecg_id": int(ecg_id)}
        selected_form = [code for code in scp if code in set(form_codes)]
        form_row["form_codes_json"] = json.dumps(selected_form, ensure_ascii=True)
        for code in form_codes:
            form_row[f"form_{code}"] = int(code in scp)
        form_row["form_label_count"] = len(selected_form)
        form_rows.append(form_row)

    diagnostic_labels = pd.DataFrame(rows).set_index("ecg_id", drop=False)
    rhythm_labels = pd.DataFrame(rhythm_rows).set_index("ecg_id", drop=False)
    form_labels = pd.DataFrame(form_rows).set_index("ecg_id", drop=False)
    schema = {
        "ordering": "Original ptbxl_database.csv ecg_id order after parsing; ecg_id trace preserved.",
        "diagnostic_superclasses": list(DIAGNOSTIC_CLASSES),
        "diagnostic_subclasses": subclass_names,
        "rhythm_codes": rhythm_codes,
        "form_codes": form_codes,
        "main_label_rule": (
            "All SCP codes marked diagnostic=1 in scp_statements.csv; "
            "mapping to diagnostic_class; multilabel aggregation."
        ),
        "high_confidence_rule": (
            "Same rule restricted to SCP confidence >= 50; sensitivity analysis only."
        ),
        "split_rule": "strat_fold 1-8=train, 9=validation, 10=test.",
    }
    return diagnostic_labels, rhythm_labels, form_labels, schema


def prepare_metadata(metadata: pd.DataFrame) -> pd.DataFrame:
    clean = metadata.copy()
    clean.index.name = "ecg_id"
    clean["signal_row"] = np.arange(len(clean), dtype=np.int64)
    clean["split"] = clean["strat_fold"].map(FOLD_TO_SPLIT)

    recording_dates = pd.to_datetime(clean["recording_date"])
    patient_first_date = recording_dates.groupby(clean["patient_id"]).min()
    patient_temporal_split = pd.Series("test", index=patient_first_date.index, dtype=object)
    patient_temporal_split.loc[
        patient_first_date < TEMPORAL_CUTOFFS[0]
    ] = "train"
    patient_temporal_split.loc[
        (patient_first_date >= TEMPORAL_CUTOFFS[0])
        & (patient_first_date < TEMPORAL_CUTOFFS[1])
    ] = "val"
    clean["temporal_split"] = clean["patient_id"].map(patient_temporal_split)

    quality_columns = (
        "baseline_drift",
        "static_noise",
        "burst_noise",
        "electrodes_problems",
        "extra_beats",
        "pacemaker",
    )
    for column in quality_columns:
        clean[f"has_{column}"] = clean[column].notna().astype(np.int8)
    clean["quality_issue_any"] = (
        clean[[f"has_{column}" for column in quality_columns[:4]]].max(axis=1).astype(np.int8)
    )

    clean["age_model"] = clean["age"].where(clean["age"].between(0, 120))
    clean["age_valid"] = clean["age_model"].notna().astype(np.int8)
    clean["height_model"] = clean["height"].where(clean["height"].between(100, 250))
    clean["height_valid"] = clean["height_model"].notna().astype(np.int8)
    clean["weight_model"] = clean["weight"].where(clean["weight"].between(20, 300))
    clean["weight_valid"] = clean["weight_model"].notna().astype(np.int8)
    return clean


def write_signal_array(
    records: pd.DataFrame,
    data_dir: Path,
    output_path: Path,
    sampling_rate: int,
    eligible_ids: set[int],
    overwrite: bool,
) -> tuple[np.ndarray, dict[str, float]]:
    if output_path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite {output_path}; pass --overwrite")
    n_samples = EXPECTED_SAMPLES[sampling_rate]
    array = np.lib.format.open_memmap(
        output_path,
        mode="w+",
        dtype=np.float32,
        shape=(len(records), n_samples, len(LEADS)),
    )
    channel_sum = np.zeros(len(LEADS), dtype=np.float64)
    channel_sum_squares = np.zeros(len(LEADS), dtype=np.float64)
    channel_count = 0
    max_abs = np.zeros(len(LEADS), dtype=np.float64)
    min_value = np.full(len(LEADS), np.inf, dtype=np.float64)
    max_value = np.full(len(LEADS), -np.inf, dtype=np.float64)
    record_max_abs: list[float] = []
    n_train_ecgs = 0

    stem_column = "filename_lr" if sampling_rate == 100 else "filename_hr"
    for position, (ecg_id, row) in enumerate(records.iterrows()):
        signal, _ = read_record(data_dir, str(row[stem_column]), sampling_rate)
        array[position] = signal
        record_max_abs.append(float(np.max(np.abs(signal))))

        if int(ecg_id) in eligible_ids and row["split"] == "train":
            n_train_ecgs += 1
            channel_sum += signal.sum(axis=0, dtype=np.float64)
            channel_sum_squares += np.square(signal, dtype=np.float64).sum(axis=0)
            channel_count += signal.shape[0]
            max_abs = np.maximum(max_abs, np.abs(signal).max(axis=0))
            min_value = np.minimum(min_value, signal.min(axis=0))
            max_value = np.maximum(max_value, signal.max(axis=0))

        if (position + 1) % 2000 == 0 or position + 1 == len(records):
            print(
                f"[{sampling_rate} Hz] validated and converted "
                f"{position + 1}/{len(records)} records",
                flush=True,
            )

    array.flush()
    del array
    if channel_count == 0:
        raise RuntimeError("No eligible training samples were found for normalization")
    mean = channel_sum / channel_count
    variance = channel_sum_squares / channel_count - np.square(mean)
    std = np.sqrt(np.maximum(variance, 0.0))
    if np.any(std <= 0):
        raise RuntimeError(f"Zero-variance channel found: {dict(zip(LEADS, std))}")
    statistics = {
        "n_train_ecgs": n_train_ecgs,
        "n_train_samples_per_lead": int(channel_count),
        "train_mean_mV": dict(zip(LEADS, mean.tolist())),
        "train_std_mV": dict(zip(LEADS, std.tolist())),
        "train_min_mV": dict(zip(LEADS, min_value.tolist())),
        "train_max_mV": dict(zip(LEADS, max_value.tolist())),
        "train_max_abs_mV": dict(zip(LEADS, max_abs.tolist())),
        "record_max_abs_mV_percentiles": {
            "p50": float(np.percentile(record_max_abs, 50)),
            "p95": float(np.percentile(record_max_abs, 95)),
            "p99": float(np.percentile(record_max_abs, 99)),
            "max": float(np.max(record_max_abs)),
        },
    }
    return np.column_stack([mean, std]), statistics


def write_split_files(labels: pd.DataFrame, metadata: pd.DataFrame, output_dir: Path) -> None:
    eligible = labels[labels["eligible_main"].eq(1)].index
    for split_column, directory_name in (
        ("split", "splits"),
        ("temporal_split", "splits_temporal"),
    ):
        split_dir = output_dir / directory_name
        split_dir.mkdir(exist_ok=True)
        for split in SPLIT_ORDER:
            split_ids = eligible[metadata.loc[eligible, split_column].eq(split)]
            metadata_columns = [
                "patient_id",
                "signal_row",
                "strat_fold",
                split_column,
                "age_model",
                "sex",
                "quality_issue_any",
            ]
            label_columns = [f"dx_{name}" for name in DIAGNOSTIC_CLASSES]
            frame = metadata.loc[split_ids, metadata_columns].join(
                labels.loc[split_ids, label_columns]
            )
            frame.insert(0, "ecg_id", frame.index.astype(np.int64))
            frame.insert(1, "split_position", np.arange(len(frame), dtype=np.int64))
            frame.to_csv(split_dir / f"{split}.csv", index=False)


def class_count_table(labels: pd.DataFrame) -> pd.DataFrame:
    eligible = labels[labels["eligible_main"].eq(1)]
    rows: list[dict[str, object]] = []
    for diagnostic_class in DIAGNOSTIC_CLASSES:
        column = f"dx_{diagnostic_class}"
        row: dict[str, object] = {"class": diagnostic_class}
        for split in SPLIT_ORDER:
            subset = eligible[eligible["split"].eq(split)]
            row[f"n_{split}"] = int(subset[column].sum())
            row[f"prevalence_{split}"] = float(subset[column].mean())
        row["n_all"] = int(eligible[column].sum())
        row["prevalence_all"] = float(eligible[column].mean())
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("processed"))
    parser.add_argument(
        "--resolutions",
        choices=("none", "100", "500", "both"),
        default="both",
        help="Which arrays to materialize; 'none' only writes manifests/labels.",
    )
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    data_dir = args.data_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata_path = data_dir / "ptbxl_database.csv"
    statements_path = data_dir / "scp_statements.csv"
    metadata = pd.read_csv(metadata_path, index_col="ecg_id")
    metadata = metadata.sort_index()
    statements = pd.read_csv(statements_path, index_col=0)
    if not metadata.index.is_unique:
        raise ValueError("ecg_id is not unique in ptbxl_database.csv")
    if "scp_codes" not in metadata or "filename_lr" not in metadata or "filename_hr" not in metadata:
        raise ValueError("Required PTB-XL metadata columns are missing")

    patient_fold_counts = metadata.groupby("patient_id")["strat_fold"].nunique()
    if patient_fold_counts.gt(1).any():
        raise ValueError("Official folds are not patient-disjoint")

    clean_metadata = prepare_metadata(metadata)
    diagnostic_labels, rhythm_labels, form_labels, schema = build_labels(metadata, statements)
    clean_metadata.to_csv(output_dir / "metadata_clean.csv")
    diagnostic_labels.to_csv(output_dir / "labels_diagnostic.csv", index=False)
    rhythm_labels.to_csv(output_dir / "labels_rhythm.csv", index=False)
    form_labels.to_csv(output_dir / "labels_form.csv", index=False)
    class_count_table(diagnostic_labels).to_csv(output_dir / "class_counts_by_split.csv", index=False)
    write_split_files(diagnostic_labels, clean_metadata, output_dir)
    (output_dir / "label_schema.json").write_text(
        json.dumps(schema, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    eligible_ids = set(
        diagnostic_labels.index[diagnostic_labels["eligible_main"].eq(1)].astype(int)
    )
    normalization_summary: dict[str, object] = {}
    requested = {"none": [], "100": [100], "500": [500], "both": [100, 500]}[
        args.resolutions
    ]
    for sampling_rate in requested:
        output_path = output_dir / f"signals_{sampling_rate}hz_mV.npy"
        stats, summary = write_signal_array(
            clean_metadata,
            data_dir,
            output_path,
            sampling_rate,
            eligible_ids,
            args.overwrite,
        )
        stats_frame = pd.DataFrame(stats, columns=["mean_mV", "std_mV"])
        stats_frame["lead"] = list(LEADS)
        stats_frame = stats_frame[["lead", "mean_mV", "std_mV"]]
        stats_frame.to_csv(output_dir / f"normalization_{sampling_rate}hz.csv", index=False)
        normalization_summary[str(sampling_rate)] = summary

    summary = {
        "source": {
            "metadata_file": metadata_path.name,
            "metadata_sha256": sha256_file(metadata_path),
            "scp_statements_sha256": sha256_file(statements_path),
            "n_ecgs": int(len(metadata)),
            "n_patients": int(metadata["patient_id"].nunique()),
            "date_min": str(metadata["recording_date"].min()),
            "date_max": str(metadata["recording_date"].max()),
        },
        "cohort": {
            "n_total": int(len(diagnostic_labels)),
            "n_main_eligible": int(diagnostic_labels["eligible_main"].sum()),
            "n_excluded_no_diagnostic_superclass": int(
                diagnostic_labels["eligible_main"].eq(0).sum()
            ),
            "split_counts": {
                split: int(
                    (
                        diagnostic_labels["eligible_main"].eq(1)
                        & diagnostic_labels["split"].eq(split)
                    ).sum()
                )
                for split in SPLIT_ORDER
            },
            "split_patient_counts": {
                split: int(
                    clean_metadata.loc[
                        diagnostic_labels.index[
                            diagnostic_labels["eligible_main"].eq(1)
                            & diagnostic_labels["split"].eq(split)
                        ],
                        "patient_id",
                    ].nunique()
                )
                for split in SPLIT_ORDER
            },
            "temporal_split_counts": {
                split: int(
                    (
                        diagnostic_labels["eligible_main"].eq(1)
                        & clean_metadata["temporal_split"].eq(split)
                    ).sum()
                )
                for split in SPLIT_ORDER
            },
            "temporal_split_patient_counts": {
                split: int(
                    clean_metadata.loc[
                        diagnostic_labels.index[
                            diagnostic_labels["eligible_main"].eq(1)
                            & clean_metadata["temporal_split"].eq(split)
                        ],
                        "patient_id",
                    ].nunique()
                )
                for split in SPLIT_ORDER
            },
            "temporal_split_rule": (
                "All records of a patient follow the patient's first recording date: "
                "<1997-01-01 train; 1997-01-01 to <1999-01-01 validation; "
                ">=1999-01-01 test."
            ),
        },
        "labels": {
            "multilabel_fraction": float(
                diagnostic_labels.loc[
                    diagnostic_labels["eligible_main"].eq(1), "label_count_dx"
                ].gt(1).mean()
            ),
            "n_official_high_confidence_class_set_differences": int(
                (
                    diagnostic_labels["diagnostic_superclass_json"]
                    != diagnostic_labels["high_confidence_superclass_json"]
                ).sum()
            ),
        },
        "signals": normalization_summary,
        "software": {
            "python": sys.version,
            "platform": platform.platform(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "headers": asdict(
            parse_header(data_dir / f"{metadata.iloc[0]['filename_lr']}.hea", 100)
        ),
    }
    (output_dir / "preprocessing_report.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary["cohort"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
