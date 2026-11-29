"""Specialist 3: levels bids onto the spec's scope, finds exclusions and conditions, and recommends an award."""
from __future__ import annotations

import re

from .compliance import tokens, _num_ok
from .docs import load_csv_dicts, load_lines
from .spec import extract_requirements
from .units import money, parse_quantities

EXCL_WORDS = re.compile(r"\bexclu|not included|by others|not in (?:our|this) (?:scope|price)|\bomit", re.I)
QUAL_WORDS = re.compile(r"subject to|escalat|assum|valid|firm (?:price )?for|clarif|conditional|provided that", re.I)
RANGE_RE = re.compile(r"(\d{1,3})\s*(?:-|–|to)\s*(\d{1,3})\s*(weeks?|wks)", re.I)
SINGLE_WEEKS = re.compile(r"(\d{1,3})\s*(weeks?|wks)", re.I)
VALID_RE = re.compile(r"(?:valid(?: for)?|firm (?:price )?for)\s*(\d{1,3})\s*days", re.I)
BASE_RE = re.compile(r"base bid|lump sum|total price|bid price|quoted price|total", re.I)


def scope_items(spec: dict) -> list[dict]:
    """Deliverables a bid must cover: execution items plus warranty."""
    items = []
    for r in spec["requirements"]:
        if r["part"] == "execution" or (r["part"] == "general" and "warr" in tokens(r["label"])):
            key = tokens(r["label"]) | {t for t in tokens(r["text"].split(":", 1)[-1]) if t in DISTINCT}
            items.append({"scope_id": r["id"], "item": r["label"], "requirement": r["text"], "key_terms": sorted(key),
                          "label_terms": sorted(tokens(r["label"])), "kind": r["kind"], "bound": r.get("bound"),
                          "values": r["values"], "spec_source": r["source"]})
    return items


# Words specific enough to identify a scope item on their own.
DISTINCT = {"unloading", "rigging", "neta", "startup", "start-up", "commissioning", "arc", "flash", "coordination",
            "training", "spare", "warr", "testing", "freight", "installation", "insurance", "bond", "drawing", "submittal"}


def _split_items(s: str) -> list[str]:
    return [x.strip(" .-") for x in re.split(r"[;,]|\.\s", s) if x.strip(" .-")]


def parse_bid(path: str) -> dict:
    lines = load_lines(path)
    base = None
    excl, incl, quals = [], [], []
    lead = None
    validity = None
    in_excl = False
    for ln in lines:
        t = ln.text.strip()
        low = t.lower()
        if base is None and BASE_RE.search(t) and money(t) is not None:
            base = {"amount": money(t), "source": ln.source()}
            continue
        if lead is None and "lead" in low:
            m = RANGE_RE.search(t)
            if m:
                lead = {"min_weeks": int(m.group(1)), "max_weeks": int(m.group(2)), "source": ln.source()}
            elif (m := SINGLE_WEEKS.search(t)):
                lead = {"min_weeks": int(m.group(1)), "max_weeks": int(m.group(1)), "source": ln.source()}
        if validity is None and (m := VALID_RE.search(t)):
            validity = {"days": int(m.group(1)), "source": ln.source()}
        if low.startswith("exclusion") or low.startswith("excludes") or low.startswith("excluded"):
            in_excl = True
            rest = t.split(":", 1)[1] if ":" in t else ""
            for part in _split_items(rest):
                excl.append({"text": part, "source": ln.source(part)})
            # a sentence after the list on the same line ("Arc flash study by others.") is handled below
            continue
        if in_excl and t.startswith(("-", "•", "*")):
            excl.append({"text": t.lstrip("-•* "), "source": ln.source()})
            continue
        in_excl = False
        for sent in re.split(r"(?<=\.)\s+", t):
            if EXCL_WORDS.search(sent):
                excl.append({"text": sent, "source": ln.source(sent)})
            elif QUAL_WORDS.search(sent):
                quals.append({"text": sent, "source": ln.source(sent)})
            else:
                incl.append({"text": sent.lstrip("-•* "), "source": ln.source(sent)})
    return {"document": lines[0].doc if lines else path, "bidder": _bidder(lines), "base_bid": base, "lead_time": lead,
            "validity": validity, "exclusions": excl, "qualifications": quals, "inclusions": incl}


def _bidder(lines) -> str:
    for ln in lines[:4]:
        m = re.search(r"(Bidder\s+\w+|Vendor\s+\w+)", ln.text)
        if m:
            return m.group(1)
    return lines[0].doc if lines else "unknown"


def _hits(item: dict, entries: list[dict]) -> list[dict]:
    out = []
    for e in entries:
        et = tokens(e["text"])
        strong = et & set(item["key_terms"]) & DISTINCT
        if not (set(item["key_terms"]) & DISTINCT) and set(item["label_terms"]) <= et:
            strong = set(item["label_terms"])   # item has no distinctive word: require its whole label
        if strong:
            out.append({**e, "matched": sorted(strong)})
    return out


def level(spec_path: str, bid_paths: list[str], allowances_csv: str | None = None) -> dict:
    spec = extract_requirements(spec_path)
    items = scope_items(spec)
    allow = {}
    if allowances_csv:
        for row_no, row in load_csv_dicts(allowances_csv):
            try:
                allow[row["scope_id"]] = {"amount": float(row["allowance_usd"]), "basis": row.get("basis", ""),
                                          "source": {"document": allowances_csv.replace("\\", "/").split("/")[-1], "page": 1,
                                                     "line": row_no, "quote": f"{row['scope_id']}, {row.get('scope_item','')}, {row['allowance_usd']}"}}
            except (KeyError, ValueError):
                continue
    results = []
    for path in bid_paths:
        b = parse_bid(path)
        rows, adds, unknown_cost, flags = [], 0.0, [], []
        for it in items:
            ex = _hits(it, b["exclusions"])
            inc = _hits(it, b["inclusions"])
            row = {"scope_id": it["scope_id"], "item": it["item"], "spec_source": it["spec_source"]}
            if ex:
                row.update(status="excluded", evidence=[e["source"] for e in ex])
                if inc:
                    row["note"] = "Partly included: " + "; ".join(e["text"] for e in inc)[:160]
            elif inc:
                row.update(status="included", evidence=[e["source"] for e in inc])
                if it["kind"] == "numeric":   # e.g. startup days, training hours, warranty length
                    for need in it["values"]:
                        stated = [q for e in inc for q in parse_quantities(e["text"]) if q.unit == need["unit"]]
                        if stated and not any(_num_ok(it["bound"] or "min", q.value, need["value"]) for q in stated):
                            row.update(status="short", note=f"Bid offers {', '.join(q.text for q in stated)}; spec requires {it['bound'] or ''} {need['text']}".replace("  ", " "))
                        elif not stated:
                            row.setdefault("note", f"Included, but the bid does not state the {need['text']} the spec requires.")
            else:
                row.update(status="not_mentioned", evidence=[],
                           note="The bid neither includes nor excludes this. Ask the bidder to confirm.")
            if row["status"] in ("excluded", "short", "not_mentioned"):
                a = allow.get(it["scope_id"])
                if a:
                    row["adjustment"] = {"amount": a["amount"], "basis": a["basis"], "source": a["source"]}
                    adds += a["amount"]
                else:
                    row["adjustment"] = None
                    unknown_cost.append(it["scope_id"])
            rows.append(row)
        not_mentioned = [r["scope_id"] for r in rows if r["status"] == "not_mentioned"]
        if b["base_bid"] is None:
            flags.append("Base bid amount not found in the document.")
        if unknown_cost:
            flags.append(f"No estimator allowance for {', '.join(unknown_cost)}: leveled price is a lower bound.")
        if not_mentioned:
            flags.append(f"Scope not mentioned: {', '.join(not_mentioned)}. Confirm with bidder before award.")
        for q in b["qualifications"]:
            if re.search(r"escalat", q["text"], re.I):
                flags.append("Price escalation clause: final price is not fixed.")
        conf = 0.9 - 0.06 * len(not_mentioned) - 0.08 * len(unknown_cost) - (0.3 if b["base_bid"] is None else 0)
        leveled = (b["base_bid"]["amount"] + adds) if b["base_bid"] else None
        results.append({"bidder": b["bidder"], "document": b["document"], "base_bid": b["base_bid"],
                        "adjustments_total": adds, "leveled_price": leveled, "lead_time": b["lead_time"], "validity": b["validity"],
                        "scope": rows, "exclusions": b["exclusions"], "qualifications": b["qualifications"], "flags": flags,
                        "confidence": round(max(0.2, conf), 2), "needs_human": conf < 0.7 or bool(unknown_cost)})
    ranked = sorted([r for r in results if r["leveled_price"] is not None], key=lambda r: r["leveled_price"])
    rec = None
    if ranked:
        w = ranked[0]
        lowest_base = min(ranked, key=lambda r: r["base_bid"]["amount"])
        reasons = [f"Lowest leveled price: ${w['leveled_price']:,.0f} (base ${w['base_bid']['amount']:,.0f} + ${w['adjustments_total']:,.0f} for missing scope)."]
        if lowest_base is not w:
            reasons.append(f"{lowest_base['bidder']} has the lowest base bid (${lowest_base['base_bid']['amount']:,.0f}) but levels to ${lowest_base['leveled_price']:,.0f} once its exclusions are priced.")
        if len(ranked) > 1:
            gap = ranked[1]["leveled_price"] - w["leveled_price"]
            reasons.append(f"Next: {ranked[1]['bidder']} at ${ranked[1]['leveled_price']:,.0f} (${gap:,.0f} more).")
            close = gap < 0.02 * w["leveled_price"]
        else:
            close = False
        if w["flags"]:
            reasons.append("Before award: " + " ".join(w["flags"]))
        conf = min(w["confidence"], 0.6 if close else 0.9)
        rec = {"award_to": w["bidder"], "reasons": reasons, "confidence": round(conf, 2),
               "needs_human": True,   # an award is a commitment: always for a person to sign off
               "why_human": "Awarding a contract cannot be undone; Bidbench recommends, a person decides."
                            + (" The top two leveled prices are within 2%." if close else "")}
    return {"specialist": "bid_leveling", "section": spec["section"], "scope_items": [{k: i[k] for k in ("scope_id", "item", "requirement", "spec_source")} for i in items],
            "allowances_used": bool(allow), "bids": results, "ranking": [{"bidder": r["bidder"], "leveled_price": r["leveled_price"]} for r in ranked],
            "recommendation": rec}
