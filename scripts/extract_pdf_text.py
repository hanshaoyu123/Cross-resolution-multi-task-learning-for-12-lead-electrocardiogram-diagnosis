#!/usr/bin/env python
"""Extract PDF text into a page-indexed Markdown file using available readers."""

from __future__ import annotations

import argparse
from pathlib import Path

from common import project_path


def extract_with_pdfplumber(path: Path) -> list[str]:
    import pdfplumber

    with pdfplumber.open(path) as document:
        return [(page.extract_text() or "").strip() for page in document.pages]


def extract_with_pypdf(path: Path) -> list[str]:
    from pypdf import PdfReader

    return [(page.extract_text() or "").strip() for page in PdfReader(path).pages]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--title", default=None)
    args = parser.parse_args()
    input_path = project_path(args.input)
    output_path = project_path(args.output)
    try:
        pages = extract_with_pdfplumber(input_path)
    except Exception:
        pages = extract_with_pypdf(input_path)
    title = args.title or input_path.stem
    content = [f"# {title}", ""]
    for index, text in enumerate(pages, start=1):
        content.extend([f"## Page {index:02d}", "", text, ""])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(content), encoding="utf-8")
    print(f"Extracted {len(pages)} pages to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
