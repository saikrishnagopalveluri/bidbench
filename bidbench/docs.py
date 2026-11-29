"""Loads documents (PDF, Markdown/text, CSV) into lines that remember where they came from."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Line:
    doc: str      # file name
    page: int     # 1-based page (1 for text files)
    line: int     # 1-based line within the page (or CSV row number, header = row 1)
    text: str

    def source(self, quote: str | None = None) -> dict:
        return {"document": self.doc, "page": self.page, "line": self.line,
                "quote": (quote if quote is not None else self.text).strip()[:240]}


def load_lines(path: str | Path) -> list[Line]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Document not found: {p}")
    name = p.name
    suffix = p.suffix.lower()
    out: list[Line] = []
    if suffix == ".pdf":
        import pymupdf  # PyMuPDF
        with pymupdf.open(p) as d:
            for pi, page in enumerate(d, start=1):
                n = 0
                for raw in page.get_text("text").splitlines():
                    if raw.strip():
                        n += 1
                        out.append(Line(name, pi, n, raw.rstrip()))
    elif suffix == ".csv":
        with p.open(newline="", encoding="utf-8-sig") as f:
            for i, row in enumerate(csv.reader(f), start=1):
                out.append(Line(name, 1, i, ",".join(row)))
    else:
        page, n = 1, 0
        for raw in p.read_text(encoding="utf-8").splitlines():
            if raw.strip() == "<<<PAGE>>>":
                page, n = page + 1, 0
                continue
            if raw.strip():
                n += 1
                out.append(Line(name, page, n, raw.rstrip()))
    return out


def load_csv_dicts(path: str | Path) -> list[tuple[int, dict]]:
    """Returns (row_number, row_dict) pairs; row 1 is the header, so data starts at row 2."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Document not found: {p}")
    with p.open(newline="", encoding="utf-8-sig") as f:
        return [(i, {k.strip(): (v or "").strip() for k, v in row.items()})
                for i, row in enumerate(csv.DictReader(f), start=2)]
