#!/usr/bin/env python
"""Prepare the local Chapman-Shaoxing WFDB archive for fixed-model validation."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import resample_poly


LEADS = ("I", "II", "III", "AVR", "AVL", "AVF", "V1", "V2", "V3", "V4", "V5", "V6")
TARGET_CODES = {
    "MI": {
        "164865005": "myocardial infarction",
        "57054005": "acute myocardial infarction",
        "54329005": "anterior myocardial infarction",
    },
    "STTC": {
        "428750005": "nonspecific ST-T abnormality",
        "55930002": "ST changes",
        "429622005": "ST depression",
        "164930006": "ST interval abnormal",
        "164931005": "ST elevation",
        "164934002": "T-wave abnormal",
        "59931005": "T-wave inversion",
        "111975006": "prolonged QT interval",
        "164937009": "abnormal U wave",
    },
    "CD": {
        "270492004": "first-degree AV block",
        "195042002": "second-degree AV block",
        "54016002": "Mobitz type I AV block",
        "28189009": "Mobitz type II AV block",
        "27885002": "complete AV block",
        "233917008": "AV block",
        "698252002": "nonspecific intraventricular conduction disturbance",
        "164909002": "left bundle branch block",
        "733534002": "complete left bundle branch block",
        "251120003": "incomplete left bundle branch block",
        "59118001": "right bundle branch block",
        "713427006": "complete right bundle branch block",
        "713426002": "incomplete right bundle branch block",
        "6374002": "bundle branch block",
        "445118002": "left anterior fascicular block",
        "445211001": "left posterior fascicular block",
        "164947007": "prolonged PR interval",
        "74390002": "Wolff-Parkinson-White pattern",
        "195060002": "ventricular pre-excitation",
    },
    "HYP": {
        "164873001": "left ventricular hypertrophy",
        "55827005": "left ventricular high voltage",
        "89792004": "right ventricular hypertrophy",
        "446358003": "right atrial hypertrophy",
        "446813000": "left atrial hypertrophy",
        "67741000119109": "left atrial enlargement",
        "67751000119106": "right atrial high voltage",
    },
}
SR_CODE = "426783006"
PTBXL_CLASSES = ("NORM", "MI", "STTC", "CD", "HYP")
PTBXL_SUBCLASSES = (
    "AMI", "CLBBB", "CRBBB", "ILBBB", "IMI", "IRBBB", "ISCA", "ISCI",
    "ISC_", "IVCD", "LAFB/LPFB", "LAO/LAE", "LMI", "LVH", "NORM", "NST_",
    "PMI", "RAO/RAE", "RVH", "SEHYP", "STTC", "WPW", "_AVB",
)
PTBXL_RHYTHM = (
    "SR", "AFIB", "STACH", "SARRH", "SBRAD", "PACE", "SVARR", "BIGU",
    "AFLT", "SVTAC", "PSVT", "TRIGU",
)
PTBXL_FORMS = (
    "NDT", "NST_", "DIG", "LNGQT", "ABQRS", "PVC", "STD_", "VCLVH",
    "QWAVE", "LOWT", "NT_", "PAC", "LPR", "INVT", "LVOLT", "HVOLT",
    "TAB_", "STE_", "PRC(S)",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-csv", type=Path, default=Path("external/chapman_shaoxing/metadata_audit.csv"))
    parser.add_argument("--dataset-dir", type=Path, default=Path("Chapman-Shaoxing Dataset"))
    parser.add_argument("--ptbxl-dir", type=Path, default=Path("processed"))
    parser.add_argument("--output-dir", type=Path, default=Path("external/chapman_shaoxing/processed"))
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    dataset_dir = args.dataset_dir.resolve()
    ptbxl_dir = args.ptbxl_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    signals_500_path = output_dir / "signals_500hz_mV.npy"
    signals_100_path = output_dir / "signals_100hz_mV.npy"
    if not args.overwrite and (signals_500_path.exists() or signals_100_path.exists()):
        raise FileExistsError("External arrays exist; pass --overwrite to rebuild")

    metadata = pd.read_csv(args.audit_csv)
    condition_table = pd.read_csv(
        dataset_dir / "ConditionNames_SNOMED-CT.csv",
        encoding="utf-8-sig",
    )
    local_known_codes = set(condition_table["Snomed_CT"].astype(str))
    code_set = metadata["snomed_codes"].fillna("").map(
        lambda value: set(str(value).split(";")) if value else set()
    )
    mapped_columns = {}
    for class_name, codes in TARGET_CODES.items():
        mapped_columns[class_name] = code_set.map(lambda values: int(bool(values & set(codes))))
    any_mapped = pd.concat(mapped_columns, axis=1).max(axis=1).astype(int)
    norm_proxy = code_set.map(lambda values: int(values == {SR_CODE}))
    strict_mappable = code_set.map(
        lambda values: int(all(code in local_known_codes for code in values))
    )
    eligible = ((any_mapped == 1) | (norm_proxy == 1)).astype(int)

    selected = metadata.loc[eligible.eq(1)].reset_index(drop=True)
    selected_codes = code_set.loc[eligible.eq(1)].reset_index(drop=True)
    selected["ecg_id"] = np.arange(1, len(selected) + 1, dtype=np.int64)
    selected["patient_id"] = selected["ecg_id"]
    selected["split"] = "test"
    selected["temporal_split"] = "test"
    selected["strat_fold"] = 0
    selected["signal_row"] = np.arange(len(selected), dtype=np.int64)
    selected["age_model"] = pd.to_numeric(selected["age"], errors="coerce")
    selected["age_valid"] = selected["age_model"].notna().astype(np.int8)
    selected["sex_numeric"] = selected["sex"].map({"Male": 1, "Female": 0})
    selected["strict_mappable"] = strict_mappable.loc[eligible.eq(1)].to_numpy()
    selected["dx_NORM"] = norm_proxy.loc[eligible.eq(1)].to_numpy()
    for class_name, values in mapped_columns.items():
        selected[f"dx_{class_name}"] = values.loc[eligible.eq(1)].to_numpy()
    selected["label_count_dx"] = selected[
        [f"dx_{class_name}" for class_name in PTBXL_CLASSES]
    ].sum(axis=1)

    # The physical signal conversion and PTB-XL training normalization are kept
    # deliberately separate. External statistics are never used for model input
    # normalization.
    n_records = len(selected)
    signal_500 = np.lib.format.open_memmap(
        signals_500_path,
        mode="w+",
        dtype=np.float32,
        shape=(n_records, 5000, 12),
    )
    signal_100 = np.lib.format.open_memmap(
        signals_100_path,
        mode="w+",
        dtype=np.float32,
        shape=(n_records, 1000, 12),
    )
    for position, row in selected.iterrows():
        data_path = dataset_dir / row["data_path"]
        expected_bytes = 24 + 5000 * 12 * 2
        if data_path.stat().st_size != expected_bytes:
            raise ValueError(f"Unexpected signal size: {data_path}")
        raw = np.fromfile(data_path, dtype="<i2", offset=24, count=5000 * 12)
        if raw.size != 5000 * 12:
            raise ValueError(f"Unexpected signal length: {data_path}")
        physical = raw.reshape(5000, 12).astype(np.float32) / 1000.0
        signal_500[position] = physical
        signal_100[position] = resample_poly(physical, up=1, down=5, axis=0)
        if (position + 1) % 1000 == 0 or position + 1 == n_records:
            print(f"converted {position + 1}/{n_records}", flush=True)
    signal_500.flush()
    signal_100.flush()
    del signal_500, signal_100

    # Reuse the PTB-XL training-set normalization for external inference.
    shutil.copy2(
        ptbxl_dir / "normalization_100hz.csv",
        output_dir / "normalization_100hz.csv",
    )
    shutil.copy2(
        ptbxl_dir / "normalization_500hz.csv",
        output_dir / "normalization_500hz.csv",
    )
    shutil.copy2(ptbxl_dir / "label_schema.json", output_dir / "label_schema.json")
    output_dir.mkdir(exist_ok=True)

    metadata_clean = pd.DataFrame(
        {
            "ecg_id": selected["ecg_id"],
            "patient_id": selected["patient_id"],
            "age": selected["age"],
            "sex": selected["sex_numeric"],
            "height": np.nan,
            "weight": np.nan,
            "nurse": np.nan,
            "site": np.nan,
            "device": "Chapman-Shaoxing",
            "recording_date": "",
            "report": "",
            "scp_codes": selected["snomed_codes"],
            "heart_axis": "",
            "strat_fold": 0,
            "filename_lr": "",
            "filename_hr": "",
            "signal_row": selected["signal_row"],
            "split": "test",
            "temporal_split": "test",
            "age_model": selected["age_model"],
            "age_valid": selected["age_valid"],
            "height_valid": 0,
            "weight_valid": 0,
            "has_baseline_drift": 0,
            "has_static_noise": 0,
            "has_burst_noise": 0,
            "has_electrodes_problems": 0,
            "has_extra_beats": 0,
            "has_pacemaker": 0,
            "quality_issue_any": 0,
            "record_id": selected["record_id"],
            "strict_mappable": selected["strict_mappable"],
        }
    ).set_index("ecg_id")
    metadata_clean.to_csv(output_dir / "metadata_clean.csv")

    labels_diagnostic = pd.DataFrame(
        {
            "ecg_id": selected["ecg_id"],
            "signal_row": selected["signal_row"],
            "split": "test",
            "diagnostic_superclass_json": selected[
                [f"dx_{name}" for name in PTBXL_CLASSES]
            ].apply(
                lambda row: json.dumps(
                    [name for name in PTBXL_CLASSES if row[f"dx_{name}"] == 1]
                ),
                axis=1,
            ),
            "diagnostic_subclass_json": "[]",
            "high_confidence_superclass_json": selected[
                [f"dx_{name}" for name in PTBXL_CLASSES]
            ].apply(
                lambda row: json.dumps(
                    [name for name in PTBXL_CLASSES if row[f"dx_{name}"] == 1]
                ),
                axis=1,
            ),
            "diagnostic_scp_codes_json": selected["snomed_codes"].map(
                lambda value: json.dumps(
                    {code: 100.0 for code in str(value).split(";") if code}
                )
            ),
            "label_count_dx": selected["label_count_dx"],
            "eligible_main": 1,
        }
    )
    for class_name in PTBXL_CLASSES:
        labels_diagnostic[f"dx_{class_name}"] = selected[f"dx_{class_name}"].to_numpy()
        labels_diagnostic[f"dx_hc_{class_name}"] = selected[f"dx_{class_name}"].to_numpy()
    for subclass in PTBXL_SUBCLASSES:
        labels_diagnostic[f"sub_{subclass}"] = 0
    labels_diagnostic = labels_diagnostic.set_index("ecg_id", drop=False)
    labels_diagnostic.to_csv(output_dir / "labels_diagnostic.csv", index=False)

    labels_rhythm = pd.DataFrame(
        {
            "ecg_id": selected["ecg_id"],
            "rhythm_codes_json": "[]",
            "rhythm_label_count": 0,
        }
    )
    for rhythm in PTBXL_RHYTHM:
        labels_rhythm[f"rhythm_{rhythm}"] = 0
    labels_rhythm.to_csv(output_dir / "labels_rhythm.csv", index=False)

    labels_form = pd.DataFrame(
        {
            "ecg_id": selected["ecg_id"],
            "form_codes_json": "[]",
            "form_label_count": 0,
        }
    )
    for form in PTBXL_FORMS:
        labels_form[f"form_{form}"] = 0
    labels_form.to_csv(output_dir / "labels_form.csv", index=False)

    splits_dir = output_dir / "splits"
    splits_dir.mkdir(exist_ok=True)
    metadata_columns = [
        "ecg_id",
        "patient_id",
        "signal_row",
        "strat_fold",
        "split",
        "age_model",
        "sex",
        "quality_issue_any",
        "record_id",
        "strict_mappable",
    ]
    label_columns = [f"dx_{name}" for name in PTBXL_CLASSES]
    split_frame = metadata_clean.reset_index()[metadata_columns].join(
        labels_diagnostic.set_index("ecg_id")[label_columns],
        on="ecg_id",
    )
    split_frame.insert(1, "split_position", np.arange(len(split_frame)))
    split_frame.to_csv(splits_dir / "test.csv", index=False)

    mapping_rows = []
    for class_name, codes in TARGET_CODES.items():
        for code, name in codes.items():
            mapping_rows.append(
                {
                    "snomed_code": code,
                    "condition_name": name,
                    "ptbxl_superclass": class_name,
                }
            )
    pd.DataFrame(mapping_rows).to_csv(
        output_dir / "external_target_mapping.csv", index=False
    )
    pd.DataFrame(
        {
            "class": PTBXL_CLASSES,
            "n_positive": [
                int(labels_diagnostic[f"dx_{name}"].sum()) for name in PTBXL_CLASSES
            ],
            "prevalence": [
                float(labels_diagnostic[f"dx_{name}"].mean()) for name in PTBXL_CLASSES
            ],
        }
    ).to_csv(output_dir / "class_counts.csv", index=False)
    strict_subset = labels_diagnostic[selected["strict_mappable"].to_numpy() == 1]
    report = {
        "source_records": int(len(metadata)),
        "eligible_records": int(len(selected)),
        "excluded_non_target_or_rhythm_only": int(len(metadata) - len(selected)),
        "strict_mappable_records": int(len(strict_subset)),
        "sampling_rate": 500,
        "duration_seconds": 10,
        "native_500hz_file_offset_bytes": 24,
        "input_normalization": "PTB-XL training-set per-lead mean/std",
        "label_rules": TARGET_CODES,
        "NORM_proxy": "exactly one code: 426783006 (sinus rhythm)",
        "patient_id_note": (
            "The local release does not provide patient identifiers. patient_id "
            "is set equal to ecg_id and all bootstrap analyses are record-level."
        ),
        "paper_version_note": (
            "The supplied Scientific Data article reports 25770 SPH records; "
            "the local WFDB archive contains 45152 records and is the validation source."
        ),
    }
    (output_dir / "preprocessing_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
