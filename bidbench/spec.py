"""Specialist 1: reads a specification section (CSI MasterFormat style) into structured, cited requirements."""
from __future__ import annotations

import re

from .docs import Line, load_lines
from .units import nema, parse_quantities, standards

PART_RE = re.compile(r"^\s*PART\s+(\d)\b\s*[-–—]?\s*(.*)$", re.I)
ART_RE = re.compile(r"^\s*(\d\.\d{1,2})\s+([A-Z][A-Z0-9 ,/&()\-]+)$")
PARA_RE = re.compile(r"^\s*([A-Z])\.\s+(.*)$")
SUB_RE = re.compile(r"^\s*(\d{1,2})\.\s+(.*)$")
SECTION_RE = re.compile(r"SECTION\s+(\d{2}\s?\d{2}\s?\d{2})\s*[-–—]?\s*(.*)", re.I)

MIN_RE = re.compile(r"not less than|minimum|at least|or greater|or higher|\bmin\.?\b", re.I)
MAX_RE = re.compile(r"not (?:more|greater) than|maximum|or less|or lower|\bmax\.?\b|not to exceed", re.I)
PARTS = {"1": "general", "2": "products", "3": "execution"}


def _label(text: str) -> str:
    """'Interrupting rating: not less than 65 kA' -> 'interrupting rating'."""
    if ":" in text[:70]:
        return text.split(":", 1)[0].strip().lower()
    words = re.findall(r"[A-Za-z][A-Za-z\-]+", text)
    return " ".join(words[:5]).lower()


def classify(text: str) -> dict:
    """Works out what kind of check a requirement needs and the values to check against."""
    body = text.split(":", 1)[1] if ":" in text[:70] else text
    q = parse_quantities(body)
    stds = sorted(standards(body))
    nm = nema(body)
    if nm and not q:
        return {"kind": "nema", "values": [nm]}
    if q:
        bound = "min" if MIN_RE.search(body) else "max" if MAX_RE.search(body) else "exact"
        return {"kind": "numeric", "bound": bound, "values": [{"value": x.value, "unit": x.unit, "text": x.text} for x in q]}
    if stds:
        return {"kind": "standard", "values": stds}
    return {"kind": "text", "values": []}


def extract_requirements(spec_path: str) -> dict:
    lines = load_lines(spec_path)
    section = {"number": None, "title": None}
    part = article = None
    reqs: list[dict] = []
    cur: dict | None = None

    def flush():
        nonlocal cur
        if cur:
            cur["text"] = re.sub(r"\s+", " ", cur["text"]).strip()
            cur.update(classify(cur["text"]))
            cur["label"] = _label(cur["text"])
            reqs.append(cur)
        cur = None

    para = None
    for ln in lines:
        t = ln.text.strip()
        if section["number"] is None and (m := SECTION_RE.search(t)):
            section = {"number": m.group(1), "title": m.group(2).strip() or None}
            continue
        if (m := PART_RE.match(t)):
            flush(); part = PARTS.get(m.group(1), m.group(1)); article = None; para = None
            continue
        if (m := ART_RE.match(t)):
            flush(); article = {"id": m.group(1), "title": m.group(2).strip().title()}; para = None
            continue
        if article and (m := PARA_RE.match(t)):
            flush(); para = m.group(1)
            cur = {"id": f"{article['id']}.{para}", "part": part, "article": article["title"], "text": m.group(2),
                   "source": ln.source()}
            continue
        if article and para and (m := SUB_RE.match(t)):
            flush()
            cur = {"id": f"{article['id']}.{para}.{m.group(1)}", "part": part, "article": article["title"], "text": m.group(2),
                   "source": ln.source()}
            continue
        if cur and not t.startswith("END OF SECTION"):
            cur["text"] += " " + t   # wrapped line
    flush()
    # A paragraph that only introduces sub-items ("A. Ratings:" followed by 1., 2.) is a heading, not a requirement.
    ids = {r["id"] for r in reqs}
    reqs = [r for r in reqs if not any(i.startswith(r["id"] + ".") for i in ids) or len(r["text"]) > 60]
    return {"specialist": "spec_reader", "section": section, "document": lines[0].doc if lines else spec_path,
            "requirement_count": len(reqs), "requirements": reqs}
