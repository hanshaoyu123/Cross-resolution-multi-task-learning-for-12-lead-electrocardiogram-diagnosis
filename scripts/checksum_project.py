#!/usr/bin/env python
"""Write SHA-256 checksums for source, configurations and processed artifacts."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from common import PROJECT_ROOT


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(8 * 1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("SHA256SUMS.project"))
    parser.add_argument("--skip-signals", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_path = (
        args.output if args.output.is_absolute() else PROJECT_ROOT / args.output
    )
    patterns = [
        "src/**/*.py",
        "scripts/**/*.py",
        "configs/**/*.yaml",
        "configs/**/*.md",
        "tests/**/*.py",
        "docs/**/*.md",
        "preprocessing/**/*.py",
        "preprocessing/**/*.md",
        "processed/*.csv",
        "processed/*.json",
        "processed/splits/**/*.csv",
        "processed/splits_temporal/**/*.csv",
        "processed/splits_cv/**/*.csv",
        "processed_bp40/*.csv",
        "processed_bp40/*.json",
        "results/formal/*.csv",
        "results/formal/*.json",
        "results/formal/*.md",
        "results/formal/figures/*",
        "results/README.md",
        "results/auxiliary/*.csv",
        "results/auxiliary/*.md",
        "results/auxiliary/figures/*",
        "results/robustness/*.md",
        "results/robustness/figures/*",
        "results/robustness_temporal/*.csv",
        "results/robustness_high_confidence/*.csv",
        "results/cv_m4/*.csv",
        "results/cv_m4/*.json",
        "results/posthoc/**/*.csv",
        "results/posthoc/**/*.json",
        "results/posthoc/**/*.md",
        "results/posthoc/**/*.png",
        "results/posthoc/**/*.pdf",
        "external/chapman_shaoxing/*.csv",
        "external/chapman_shaoxing/*.json",
        "external/chapman_shaoxing/*.md",
        "external/chapman_shaoxing/processed/*.csv",
        "external/chapman_shaoxing/processed/*.json",
        "external/chapman_shaoxing/processed/splits/*.csv",
        "external/chapman_shaoxing/results/*.csv",
        "external/chapman_shaoxing/results/*.json",
        "external/chapman_shaoxing/results/figures/**/*.png",
        "external/chapman_shaoxing/results/figures/**/*.pdf",
        "README.md",
        "PROJECT_VALIDATION.json",
        "CUDA_VALIDATION.json",
        "run_smoke.ps1",
        "setup_cuda_env.ps1",
        "pyproject.toml",
        "requirements.txt",
    ]
    if not args.skip_signals:
        patterns.extend(
            [
                "processed/*.npy",
                "processed/SHA256SUMS.generated",
                "processed_bp40/*.npy",
                "external/chapman_shaoxing/processed/*.npy",
            ]
        )

    paths: set[Path] = set()
    for pattern in patterns:
        paths.update(
            path
            for path in PROJECT_ROOT.glob(pattern)
            if path.is_file() and path.resolve() != output_path.resolve()
        )
    lines = [
        f"{digest(path)}  {path.relative_to(PROJECT_ROOT).as_posix()}"
        for path in sorted(paths)
    ]
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} checksums to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
