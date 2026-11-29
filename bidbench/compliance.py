"""Specialist 2: checks a supplier submittal against the spec, line by line, citing both documents."""
from __future__ import annotations

import re

from .docs import Line, load_lines
from .spec import extract_requirements
from .units import nema, parse_quantities, standards

STOP = {"the", "and", "of", "with", "for", "sized", "rating", "rated", "continuous", "units", "unit", "type", "per",
        "all", "each", "not", "less", "than", "more", "from", "data", "product", "rms", "symmetrical"}
# Words that mean the same thing in specs and data sheets, mapped to one concept.
SYN = {"short": "shortckt", "circuit": "shortckt", "short-circuit": "shortckt", "withstand": "shortckt", "interrupting": "shortckt", "kaic": "shortckt",
       "aic": "shortckt", "sccr": "shortckt", "voltage": "volt", "volts": "volt", "busbar": "bus", "listings": "std", "listing": "std",
       "listed": "std", "standards": "std", "standard": "std", "comply": "std", "compliance": "std", "metering": "meter",
       "accuracy": "accur", "breakers": "breaker", "enclosures": "enclosure", "material": "matl", "materials": "matl",
       "warranty": "warr", "guarantee": "warr", "capacity": "cap", "efficiency": "eff", "iplv": "eff", "sound": "noise",
       "refrigerant": "refrig", "power": "", "manufacturer": "",
       "electrical": "elec", "supply": "elec", "electric": "elec"}


def tokens(s: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z][a-z0-9\-]+", s.lower()):
        w = SYN.get(w, w)
        if w and w not in STOP and len(w) > 2:
            out.add(w.rstrip("s") if len(w) > 4 else w)
    return out


def label_of(text: str) -> tuple[str, str]:
    if ":" in text[:80]:
        a, b = text.split(":", 1)
        return a.strip(), b.strip()
    return "", text.strip()


def _similar(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _num_ok(bound: str, have: float, need: float) -> bool:
    if bound == "min":
        return have >= need - 1e-9
    if bound == "max":
        return have <= need + 1e-9
    return abs(have - need) <= max(1e-9, 0.005 * abs(need))


def check(spec_path: str, submittal_path: str, parts: tuple = ("products",), include_numeric_general: bool = True) -> dict:
    spec = extract_requirements(spec_path)
    sub = load_lines(submittal_path)
    entries = [(ln, *label_of(ln.text)) for ln in sub]
    findings = []
    for r in spec["requirements"]:
        if r["part"] not in parts and not (include_numeric_general and r["part"] == "general" and r["kind"] == "numeric"
                                            and "warr" in tokens(r["label"])):
            continue
        rt = tokens(r["label"])
        scored = sorted(((_similar(rt, tokens(lab)), ln, lab, val) for ln, lab, val in entries if lab), key=lambda x: -x[0])
        units_needed = {v["unit"] for v in r["values"]} if r["kind"] == "numeric" else set()
        if units_needed:   # prefer lines that actually state a value in the required unit
            with_unit = [s for s in scored if s[0] > 0 and units_needed & {q.unit for q in parse_quantities(s[3])}]
            scored = with_unit or scored
        best = scored[0] if scored and scored[0][0] > 0 else None
        f = {"requirement_id": r["id"], "requirement": r["text"], "kind": r["kind"], "spec_source": r["source"]}
        if not best:
            # Last try for standards: they are often listed anywhere in the data sheet.
            if r["kind"] == "standard":
                found = {s: ln for ln in sub for s in standards(ln.text)}
                have = [s for s in r["values"] if s in found]
                if have:
                    best = (0.3, found[have[0]], "", found[have[0]].text)
        if not best:
            f.update(status="missing", confidence=0.6, needs_human=True,
                     reason="No matching line found in the submittal. It may be absent or worded differently; a reviewer should confirm.",
                     submittal_sources=[])
            findings.append(f)
            continue
        score, ln, lab, val = best
        f["submittal_sources"] = [ln.source()]
        label_conf = 0.55 + 0.40 * min(1.0, score * 1.5)
        if r["kind"] == "numeric":
            have = parse_quantities(val)
            checks, missing_units = [], []
            for need in r["values"]:
                cands = [q for q in have if q.unit == need["unit"]]
                if not cands:
                    missing_units.append(need["text"]); continue
                ok = any(_num_ok(r["bound"], q.value, need["value"]) for q in cands)
                checks.append({"required": need["text"], "bound": r["bound"], "submitted": [q.text for q in cands], "ok": ok})
            bad = [c for c in checks if not c["ok"]]
            if bad:
                status = "deviates"
                reason = "; ".join(f"required {c['bound']} {c['required']}, submitted {', '.join(c['submitted'])}" for c in bad)
                conf = label_conf * 0.97
            elif checks and not missing_units:
                status, reason, conf = "complies", "; ".join(f"required {c['bound']} {c['required']}, submitted {', '.join(c['submitted'])}" for c in checks), label_conf
            else:
                status, conf = "unclear", 0.45
                reason = f"Matching line found but it does not state {', '.join(missing_units) or 'a comparable value'}."
            f["checks"] = checks
        elif r["kind"] == "standard":
            found = {s: l for l in sub for s in standards(l.text)}
            miss = [s for s in r["values"] if s not in found]
            srcs = []
            for s in r["values"]:
                if s in found and found[s].source() not in srcs:
                    srcs.append(found[s].source())
            f["submittal_sources"] = srcs or [ln.source()]
            if miss:
                status, conf = "deviates", 0.85
                reason = f"Required standards not stated in the submittal: {', '.join(miss)}. Present: {', '.join(s for s in r['values'] if s in found) or 'none'}."
            else:
                status, conf, reason = "complies", 0.9, f"All required standards stated: {', '.join(r['values'])}."
        elif r["kind"] == "nema":
            got = nema(val)
            if got is None:
                status, conf, reason = "unclear", 0.45, "Enclosure line found but no NEMA type stated."
            elif got == r["values"][0]:
                status, conf, reason = "complies", label_conf, f"NEMA {got} as required."
            else:
                status, conf, reason = "deviates", label_conf * 0.97, f"Required NEMA {r['values'][0]}, submitted NEMA {got}."
        else:
            need_t = tokens(label_of(r["text"])[1]); got_t = tokens(val)
            if need_t and need_t <= got_t:
                status, conf, reason = "complies", min(0.8, label_conf), "Submitted text contains every key term of the requirement."
            else:
                diff_need = sorted(need_t - got_t); diff_got = sorted(got_t - need_t)
                status, conf = "unclear", 0.4
                reason = (f"Wording differs: spec has {', '.join(diff_need) or '-'}; submittal has {', '.join(diff_got) or '-'}. "
                          "Possible deviation; needs an engineer's judgment.")
        f.update(status=status, confidence=round(conf, 2), needs_human=conf < 0.7 or status in ("unclear", "missing"), reason=reason)
        findings.append(f)
    counts = {k: sum(1 for x in findings if x["status"] == k) for k in ("complies", "deviates", "unclear", "missing")}
    return {"specialist": "submittal_compliance", "spec": spec["document"], "submittal": sub[0].doc if sub else submittal_path,
            "section": spec["section"], "summary": counts,
            "needs_human_count": sum(1 for x in findings if x["needs_human"]),
            "recommendation": ("Revise and resubmit" if counts["deviates"] else "Review flagged items" if counts["unclear"] + counts["missing"] else "Approve"),
            "findings": findings}
