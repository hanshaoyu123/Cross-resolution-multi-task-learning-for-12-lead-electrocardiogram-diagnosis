#!/usr/bin/env python
"""Audit the local Chapman-Shaoxing WFDB files and SNOMED label coverage."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


COMMENT_RE = re.compile(r"^#(?P<key>[^:]+):\s*(?P<value>.*)$")

CLASS_CODES = {
    "MI": {"164865005"},
    "STTC": {
        "428750005",
        "429622005",
        "164930006",
        "164931005",
        "164934002",
        "59931005",
        "111975006",
    },
    "CD": {
        "270492004",
        "195042002",
        "54016002",
        "28189009",
        "27885002",
        "233917008",
        "698252002",
        "164909002",
        "59118001",
        "164947007",
        "74390002",
        "195060002",
    },
    "HYP": {"164873001", "89792004", "446358003"},
}
SINUS_RHYTHM_CODE = "426783006"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=Path("Chapman-Shaoxing Dataset"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("external/chapman_shaoxing"),
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    dataset_dir = args.dataset_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    condition_path = dataset_dir / "ConditionNames_SNOMED-CT.csv"
    conditions: dict[str, dict[str, str]] = {}
    code_to_names: dict[str, set[str]] = defaultdict(set)
    with condition_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code = row.get("Snomed_CT", "").strip()
            if not code:
                continue
            conditions[row["Acronym Name"]] = row
            code_to_names[code].add(row["Full Name"])

    headers = sorted((dataset_dir / "WFDBRecords").rglob("*.hea"))
    metadata_rows = []
    code_counter: Counter[str] = Counter()
    combination_counter: Counter[tuple[str, ...]] = Counter()
    header_signatures: Counter[tuple[int, int, str]] = Counter()
    errors: list[str] = []
    missing_dx = 0
    missing_age = 0
    missing_sex = 0

    for header_path in headers:
        lines = header_path.read_text(encoding="ascii", errors="replace").splitlines()
        header_tokens = lines[0].split()
        if len(header_tokens) < 3 or not header_tokens[1].isdigit() or not header_tokens[2].isdigit():
            errors.append(f"bad_header:{header_path}")
            continue
        record_id = header_tokens[0]
        n_sig = int(header_tokens[1])
        sampling_rate = int(header_tokens[2])
        if len(header_tokens) >= 4 and header_tokens[3].isdigit():
            n_samples = int(header_tokens[3])
        else:
            data_candidate = header_path.with_suffix(".mat")
            if not data_candidate.exists():
                errors.append(f"missing_data:{header_path}")
                continue
            n_samples = (data_candidate.stat().st_size - 24) // (n_sig * 2)
        channel_parts = [line.split() for line in lines[1 : 1 + n_sig]]
        formats = {
            token
            for parts in channel_parts
            for token in parts[:3]
            if token in {"16", "16+24", "24", "32", "80", "212"}
        }
        data_names = {
            parts[0]
            for parts in channel_parts
            if parts and parts[0].lower().endswith(".mat")
        }
        header_signatures[(n_sig, sampling_rate, ",".join(sorted(formats)))] += 1

        comments = {}
        for line in lines[1 + n_sig :]:
            comment = COMMENT_RE.match(line.strip())
            if comment:
                comments[comment.group("key").strip()] = comment.group("value").strip()
        age = comments.get("Age", "")
        sex = comments.get("Sex", "")
        dx_text = comments.get("Dx", "")
        codes = tuple(
            sorted(code.strip() for code in dx_text.split(",") if code.strip() and code.strip() != "Unknown")
        )
        if not codes:
            missing_dx += 1
        if not age:
            missing_age += 1
        if not sex:
            missing_sex += 1
        code_counter.update(codes)
        combination_counter[codes] += 1

        data_path = header_path.parent / (
            next(iter(data_names), header_path.with_suffix(".mat").name)
        )
        expected_size = 24 + n_sig * n_samples * 2
        if len(data_names) != 1 or not data_path.exists() or data_path.stat().st_size != expected_size:
            errors.append(f"data_mismatch:{header_path}")

        code_set = set(codes)
        mapped = {
            class_name: int(bool(code_set & mapped_codes))
            for class_name, mapped_codes in CLASS_CODES.items()
        }
        any_mapped_abnormality = any(mapped.values())
        norm_proxy = int(not any_mapped_abnormality and SINUS_RHYTHM_CODE in code_set)

        metadata_rows.append(
            {
                "record_id": record_id,
                "header_path": str(header_path.relative_to(dataset_dir)),
                "data_path": str(data_path.relative_to(dataset_dir)),
                "age": age,
                "sex": sex,
                "n_sig": n_sig,
                "sampling_rate": sampling_rate,
                "n_samples": n_samples,
                "duration_sec": n_samples / sampling_rate,
                "snomed_codes": ";".join(codes),
                "n_snomed_codes": len(codes),
                "dx_NORM_proxy": norm_proxy,
                "dx_MI": mapped["MI"],
                "dx_STTC": mapped["STTC"],
                "dx_CD": mapped["CD"],
                "dx_HYP": mapped["HYP"],
                "mapped_abnormality": int(any_mapped_abnormality),
            }
        )

    metadata_path = output_dir / "metadata_audit.csv"
    with metadata_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(metadata_rows[0]))
        writer.writeheader()
        writer.writerows(metadata_rows)

    code_rows = []
    for code, count in code_counter.most_common():
        code_rows.append(
            {
                "snomed_code": code,
                "count": count,
                "names": " | ".join(sorted(code_to_names.get(code, {"UNMAPPED"}))),
            }
        )
    code_path = output_dir / "snomed_code_counts.csv"
    with code_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(code_rows[0]))
        writer.writeheader()
        writer.writerows(code_rows)

    combination_rows = [
        {"codes": ";".join(codes), "n_records": count}
        for codes, count in combination_counter.most_common()
    ]
    combinations_path = output_dir / "code_combination_counts.csv"
    with combinations_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["codes", "n_records"])
        writer.writeheader()
        writer.writerows(combination_rows)

    summary = {
        "dataset_dir": str(dataset_dir),
        "n_records": len(metadata_rows),
        "n_unique_records": len({row["record_id"] for row in metadata_rows}),
        "n_missing_dx": missing_dx,
        "n_missing_age": missing_age,
        "n_missing_sex": missing_sex,
        "header_signatures": {
            f"n_sig={key[0]},fs={key[1]},formats={key[2]}": value
            for key, value in header_signatures.items()
        },
        "n_structural_errors": len(errors),
        "structural_errors": errors[:100],
        "mapped_class_counts": {
            class_name: int(sum(row[f"dx_{class_name}"] for row in metadata_rows))
            for class_name in ("MI", "STTC", "CD", "HYP")
        },
        "norm_proxy_count": int(sum(row["dx_NORM_proxy"] for row in metadata_rows)),
        "any_mapped_abnormality_count": int(
            sum(row["mapped_abnormality"] for row in metadata_rows)
        ),
        "n_unique_snomed_codes_observed": len(code_counter),
        "n_nonempty_combinations": len(combination_counter),
        "mapping_definition": {
            "NORM_proxy": (
                "No mapped MI/STTC/CD/HYP abnormality and SNOMED 426783006 "
                "(sinus rhythm) is present."
            ),
            "MI": sorted(CLASS_CODES["MI"]),
            "STTC": sorted(CLASS_CODES["STTC"]),
            "CD": sorted(CLASS_CODES["CD"]),
            "HYP": sorted(CLASS_CODES["HYP"]),
        },
        "important_note": (
            "The local archive contains 45152 records, whereas the supplied 2022 "
            "Scientific Data article describes 25770 SPH records. The local WFDB files "
            "are treated as the authoritative external dataset in this project."
        ),
    }
    (output_dir / "audit.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
