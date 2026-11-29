"""Specialist 4: lead-time forecasting and delivery risk. Gives ranges, not single guesses, from the project's own history."""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path
from statistics import quantiles

from .docs import load_csv_dicts

RANGE = re.compile(r"(\d{1,3})\s*(?:-|–|to)\s*(\d{1,3})")


def _d(s: str) -> date | None:
    try:
        return date.fromisoformat(s.strip()) if s and s.strip() else None
    except ValueError:
        return None


def _src(path: str, row: int, quote: str) -> dict:
    return {"document": Path(path).name, "page": 1, "line": row, "quote": quote[:240]}


def _ratios(history_csv: str | None) -> dict[str, list[tuple[float, dict]]]:
    out: dict[str, list] = {}
    if not history_csv:
        return out
    for row_no, r in load_csv_dicts(history_csv):
        try:
            q, a = float(r["quoted_lead_weeks"]), float(r["actual_lead_weeks"])
        except (KeyError, ValueError):
            continue
        if q > 0:
            out.setdefault(r.get("equipment_type", "").lower(), []).append(
                (a / q, _src(history_csv, row_no, ", ".join(r.values()))))
    return out


def _q(vals: list[float], p: float) -> float:
    if len(vals) == 1:
        return vals[0]
    qs = quantiles(sorted(vals), n=20, method="inclusive")   # 5% steps
    return qs[int(p * 20) - 1] if p < 1 else max(vals)


def forecast_lead_time(equipment_type: str, quoted_min: float, quoted_max: float, history_csv: str | None = None) -> dict:
    """Realistic lead-time range (P50 and P90 weeks) from how quoted lead times compared with actual ones before."""
    hist = _ratios(history_csv)
    own = hist.get(equipment_type.lower(), [])
    pooled = [x for v in hist.values() for x in v]
    if len(own) >= 4:
        used, basis, conf = own, f"{len(own)} past {equipment_type} deliveries", 0.8
    elif pooled:
        used, basis, conf = pooled, f"only {len(own)} past {equipment_type} deliveries, so all {len(pooled)} past deliveries were pooled", 0.55
    else:
        used, basis, conf = [], "no delivery history provided; quoted range only", 0.35
    ratios = [r for r, _ in used]
    if ratios:
        p50r, p90r = _q(ratios, 0.5), _q(ratios, 0.9)
        if used is not own:
            p90r *= 1.1   # less evidence, wider range
    else:
        p50r, p90r = 1.0, 1.25
    mid = (quoted_min + quoted_max) / 2
    return {"equipment_type": equipment_type, "quoted_weeks": [quoted_min, quoted_max],
            "p50_weeks": round(mid * p50r, 1), "p90_weeks": round(quoted_max * p90r, 1),
            "slip_ratio_p50": round(p50r, 2), "slip_ratio_p90": round(p90r, 2), "basis": basis,
            "confidence": conf, "needs_human": conf < 0.6, "sources": [s for _, s in used][:12]}


def assess(po_csv: str, schedule_csv: str, history_csv: str | None = None, as_of: str | None = None,
           buffer_days: int = 14) -> dict:
    today = _d(as_of) if as_of else date.today()
    sched = {}
    for row_no, r in load_csv_dicts(schedule_csv):
        sched[r.get("needs_item", "").strip().upper()] = (row_no, r)
    items = []
    for row_no, po in load_csv_dicts(po_csv):
        item_id = next((k for k in sched if k and re.search(rf"\b{re.escape(k)}\b", po.get("item", ""), re.I)), None)
        src_po = _src(po_csv, row_no, ", ".join(po.values()))
        rec = {"po": po.get("po"), "item": po.get("item"), "vendor": po.get("vendor"), "sources": [src_po]}
        if not item_id:
            rec.update(risk="unknown", confidence=0.3, needs_human=True,
                       reason="No schedule activity found for this item, so the need date is unknown.")
            items.append(rec); continue
        s_row, act = sched[item_id]
        rec["sources"].append(_src(schedule_csv, s_row, ", ".join(act.values())))
        need = _d(act.get("start", ""))
        floatd = int(act.get("total_float_days") or 0)
        required = need - timedelta(days=buffer_days) if need else None
        m = RANGE.search(po.get("quoted_lead_weeks", ""))
        if not m or not required:
            rec.update(risk="unknown", confidence=0.3, needs_human=True, reason="Quoted lead time or activity start missing.")
            items.append(rec); continue
        fc = forecast_lead_time(po.get("equipment_type", ""), float(m.group(1)), float(m.group(2)), history_csv)
        approved = _d(po.get("submittal_approved", ""))
        clock = approved
        assumed = None
        if approved is None:
            # Lead time runs from submittal approval. Not approved yet: the earliest it can start is today.
            clock = today
            assumed = "Submittal not approved yet: forecast assumes approval today, so this is the best case."
        p50 = clock + timedelta(weeks=fc["p50_weeks"])
        p90 = clock + timedelta(weeks=fc["p90_weeks"])
        late50 = (p50 - required).days
        late90 = (p90 - required).days
        if late50 > floatd:
            risk = "high"
        elif late90 > floatd:
            risk = "medium"
        elif late90 > 0:
            risk = "low (inside float)"
        else:
            risk = "low"
        promised = _d(po.get("promised_ship", ""))
        actions = []
        if risk in ("high", "medium"):
            if approved is None:
                actions.append("Get the submittal approved now: the lead-time clock has not started.")
            actions.append("Ask the vendor for a production slot and a ship date in writing; review weekly.")
            if late90 - floatd > 21:
                actions.append("Look at partial or early shipment, an alternative source, or resequencing the install activity.")
        if promised and promised > required:
            actions.append(f"The vendor's promised ship date {promised} is already after the required-on-site date {required}.")
        rec.update(schedule_activity=act.get("activity"), need_date=str(need), required_on_site=str(required),
                   total_float_days=floatd, forecast=fc,
                   arrival={"p50": str(p50), "p90": str(p90), "clock_starts": str(clock)},
                   days_late={"p50": late50, "p90": late90}, risk=risk, assumption=assumed, actions=actions,
                   confidence=round(fc["confidence"] * (0.8 if assumed else 1.0), 2),
                   needs_human=risk == "high" or fc["needs_human"] or bool(assumed))
        items.append(rec)
    order = {"high": 0, "medium": 1, "unknown": 2, "low (inside float)": 3, "low": 4}
    items.sort(key=lambda r: (order.get(r["risk"], 5), -(r.get("days_late", {}).get("p90", -999) - r.get("total_float_days", 0))))
    return {"specialist": "delivery_risk", "as_of": str(today), "buffer_days": buffer_days,
            "summary": {k: sum(1 for i in items if i["risk"] == k) for k in order}, "items": items}
