"""Chains the specialists: each one's output feeds the next, so a package decision weighs price, compliance and schedule together."""
from __future__ import annotations

from datetime import date, timedelta

from .bids import level
from .compliance import check
from .docs import load_csv_dicts
from .risk import forecast_lead_time


def evaluate_package(spec_path: str, bid_paths: list[str], allowances_csv: str | None = None,
                     submittals: dict[str, str] | None = None, equipment_type: str = "",
                     schedule_csv: str | None = None, schedule_item: str | None = None, need_date: str | None = None,
                     history_csv: str | None = None, approval_weeks: float = 3, buffer_days: int = 14,
                     as_of: str | None = None) -> dict:
    """submittals maps bidder name (e.g. 'Bidder A') to that bidder's product-data file."""
    steps = []
    lev = level(spec_path, bid_paths, allowances_csv)
    steps.append({"step": 1, "specialist": "bid_leveling", "summary": lev["ranking"]})

    today = date.fromisoformat(as_of) if as_of else date.today()
    need, floatd, need_src = None, 0, None
    if need_date:
        need = date.fromisoformat(need_date)
    elif schedule_csv and schedule_item:
        for row_no, r in load_csv_dicts(schedule_csv):
            if r.get("needs_item", "").strip().upper() == schedule_item.upper():
                need = date.fromisoformat(r["start"]); floatd = int(r.get("total_float_days") or 0)
                need_src = {"document": schedule_csv.replace("\\", "/").split("/")[-1], "page": 1, "line": row_no,
                            "quote": ", ".join(r.values())}
    required = need - timedelta(days=buffer_days) if need else None

    comp = {}
    for bidder, path in (submittals or {}).items():
        comp[bidder] = check(spec_path, path)
    if comp:
        steps.append({"step": 2, "specialist": "submittal_compliance",
                      "summary": {b: c["summary"] for b, c in comp.items()}})

    options = []
    for b in lev["bids"]:
        opt = {"bidder": b["bidder"], "leveled_price": b["leveled_price"], "base_bid": b["base_bid"]["amount"] if b["base_bid"] else None,
               "flags": list(b["flags"]), "sources": [s for s in [b["base_bid"] and b["base_bid"]["source"], b["lead_time"] and b["lead_time"]["source"]] if s]}
        if b["lead_time"] and equipment_type:
            fc = forecast_lead_time(equipment_type, b["lead_time"]["min_weeks"], b["lead_time"]["max_weeks"], history_csv)
            start = today + timedelta(weeks=approval_weeks)
            opt["forecast"] = {"p50_weeks": fc["p50_weeks"], "p90_weeks": fc["p90_weeks"], "basis": fc["basis"],
                               "arrival_p50": str(start + timedelta(weeks=fc["p50_weeks"])),
                               "arrival_p90": str(start + timedelta(weeks=fc["p90_weeks"])),
                               "assumes": f"award and submittal approval within {approval_weeks:g} weeks of {today}"}
            if required:
                l50 = (start + timedelta(weeks=fc["p50_weeks"]) - required).days
                l90 = (start + timedelta(weeks=fc["p90_weeks"]) - required).days
                opt["days_late"] = {"p50": l50, "p90": l90}
                opt["schedule_ok"] = "yes" if l90 <= floatd else "risky" if l50 <= floatd else "no"
        if b["bidder"] in comp:
            c = comp[b["bidder"]]
            opt["compliance"] = c["summary"]
            if c["summary"]["deviates"]:
                opt["flags"].append(f"Submittal deviates from spec on {c['summary']['deviates']} items; must be resolved before release.")
        options.append(opt)
    if required:
        steps.append({"step": 3, "specialist": "delivery_risk",
                      "summary": {o["bidder"]: o.get("schedule_ok") for o in options}})

    priced = [o for o in options if o["leveled_price"] is not None]
    ok = [o for o in priced if o.get("schedule_ok") in (None, "yes")]
    risky = [o for o in priced if o.get("schedule_ok") == "risky"]
    pick = min(ok or risky or priced, key=lambda o: o["leveled_price"]) if priced else None
    cheapest = min(priced, key=lambda o: o["leveled_price"]) if priced else None
    reasons, conf = [], 0.8
    if pick:
        reasons.append(f"{pick['bidder']}: leveled ${pick['leveled_price']:,.0f}"
                       + (f", P90 arrival {pick['forecast']['arrival_p90']}" if pick.get("forecast") else "") + ".")
        if cheapest is not pick:
            reasons.append(f"{cheapest['bidder']} is cheaper (${cheapest['leveled_price']:,.0f}) but is forecast {cheapest.get('days_late',{}).get('p50','?')} days late at P50 "
                           f"against the required-on-site date {required}. Paying ${pick['leveled_price']-cheapest['leveled_price']:,.0f} more protects the schedule.")
        if not ok:
            reasons.append("No bidder is safely on time at P90; the schedule needs attention whichever bidder is chosen.")
            conf = 0.5
        if pick.get("compliance", {}).get("deviates"):
            conf = min(conf, 0.6)
        reasons += pick["flags"]
    steps.append({"step": 4, "specialist": "package_decision", "summary": pick and pick["bidder"]})
    return {"specialist": "package_evaluation", "as_of": str(today), "required_on_site": str(required) if required else None,
            "total_float_days": floatd, "need_source": need_src, "options": options,
            "recommendation": pick and {"award_to": pick["bidder"], "reasons": reasons, "confidence": conf, "needs_human": True,
                                        "why_human": "Award is irreversible and trades cost against schedule; a person signs off."},
            "trail": steps, "detail": {"leveling": lev, "compliance": comp}}
