#!/usr/bin/env python
"""Write SHA-256 checksums for all reproducibility artifacts."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(8 * 1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, default=Path("processed/SHA256SUMS.generated"))
    args = parser.parse_args()

    root = args.root.resolve()
    output_path = args.output.resolve()
    targets = [
        path
        for path in sorted((root / "preprocessing").iterdir())
        if path.is_file()
    ]
    targets.append(root / "docs" / "research_protocol_PTBXL.md")
    targets.extend(
        path
        for path in sorted((root / "processed").rglob("*"))
        if path.is_file() and path.resolve() != output_path
    )
    lines = [
        f"{digest(path)}  {path.relative_to(root).as_posix()}" for path in targets
    ]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} checksums to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
