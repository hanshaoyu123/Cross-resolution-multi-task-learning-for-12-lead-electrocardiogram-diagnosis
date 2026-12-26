#!/usr/bin/env python
"""Evaluate a trained checkpoint on one processed split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from common import project_path

from crmt_ecg.config import load_config
from crmt_ecg.evaluation import evaluate_checkpoint
from crmt_ecg.utils import configure_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--split", default="test", choices=("train", "val", "test"))
    parser.add_argument("--split-file", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--corruption", type=Path)
    parser.add_argument("--set", action="append", default=[])
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    configure_logging()
    config = load_config(project_path(args.config), args.set)
    split_dir = project_path(
        config["data"].get("split_dir", Path("processed") / "splits")
    )
    split_file = (
        project_path(args.split_file)
        if args.split_file
        else split_dir / f"{args.split}.csv"
    )
    corruption = None
    if args.corruption:
        corruption = yaml.safe_load(
            project_path(args.corruption).read_text(encoding="utf-8")
        )
    metrics = evaluate_checkpoint(
        config,
        project_path(args.checkpoint),
        split_file,
        project_path(args.output),
        corruption=corruption,
        validation_file=split_dir / "val.csv",
    )
    print(json.dumps({key: metrics[key] for key in ("macro_auroc", "macro_auprc", "macro_f1")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

