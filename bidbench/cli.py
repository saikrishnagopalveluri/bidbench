"""Command line: run any specialist, or the full demo, and get JSON plus a short readable report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import bids, compliance, pipeline, risk, spec

ROOT = Path(__file__).resolve().parents[1]


def _report(pkg: dict, comp: dict | None, rk: dict) -> str:
    out = ["# BidBench report", f"As of {pkg['as_of']}. Required on site: {pkg['required_on_site']} (float {pkg['total_float_days']} days).", ""]
    out.append("## Bids, leveled")
    out.append("| Bidder | Base | Leveled | Arrival P50 | Arrival P90 | On time? |")
    out.append("|---|---:|---:|---|---|---|")
    for o in pkg["options"]:
        fc = o.get("forecast", {})
        out.append(f"| {o['bidder']} | ${o['base_bid']:,.0f} | ${o['leveled_price']:,.0f} | {fc.get('arrival_p50','-')} | {fc.get('arrival_p90','-')} | {o.get('schedule_ok','-')} |")
    r = pkg["recommendation"]
    if r:
        out += ["", f"**Recommendation (needs sign-off): {r['award_to']}**, confidence {r['confidence']}", ""]
        out += [f"- {x}" for x in r["reasons"]]
    if comp:
        out += ["", f"## Submittal check: {comp['submittal']} ({comp['recommendation']})", "",
                "| Clause | Status | Confidence | Why | Spec | Submittal |", "|---|---|---:|---|---|---|"]
        for f in comp["findings"]:
            s = f["spec_source"]; ss = f["submittal_sources"][0] if f["submittal_sources"] else None
            out.append(f"| {f['requirement_id']} | {f['status']}{' (person)' if f['needs_human'] else ''} | {f['confidence']} | {f['reason']} | p{s['page']} l{s['line']} | "
                       + (f"p{ss['page']} l{ss['line']}" if ss else "-") + " |")
    out += ["", "## Delivery risk across open orders", "", "| PO | Item | Risk | P50 / P90 arrival | Required | Days late P50 / P90 | Float |", "|---|---|---|---|---|---|---:|"]
    for i in rk["items"]:
        a = i.get("arrival", {}); d = i.get("days_late", {})
        out.append(f"| {i['po']} | {i['item']} | {i['risk']} | {a.get('p50','-')} / {a.get('p90','-')} | {i.get('required_on_site','-')} | {d.get('p50','-')} / {d.get('p90','-')} | {i.get('total_float_days','-')} |")
    return "\n".join(out) + "\n"


def demo(out_dir: str = "out", as_of: str = "2026-11-30") -> None:
    d = ROOT / "samples" / "alpha"
    p = lambda n: str(d / n)
    pkg = pipeline.evaluate_package(p("spec_26_23_00.pdf"), [p("bid_bidder_A.pdf"), p("bid_bidder_B.pdf"), p("bid_bidder_C.pdf")],
                                    p("estimator_allowances.csv"), submittals={"Bidder A": p("submittal_bidder_A.pdf")},
                                    equipment_type="switchgear", schedule_csv=p("schedule.csv"), schedule_item="SWGR-1",
                                    history_csv=p("delivery_history.csv"), as_of=as_of)
    rk = risk.assess(p("po_log.csv"), p("schedule.csv"), p("delivery_history.csv"), as_of=as_of)
    comp = pkg["detail"]["compliance"].get("Bidder A")
    o = Path(out_dir); o.mkdir(exist_ok=True)
    (o / "package.json").write_text(json.dumps(pkg, indent=2), encoding="utf-8")
    (o / "delivery_risk.json").write_text(json.dumps(rk, indent=2), encoding="utf-8")
    (o / "report.md").write_text(_report(pkg, comp, rk), encoding="utf-8")
    print(_report(pkg, comp, rk))
    print(f"Wrote {o / 'package.json'}, {o / 'delivery_risk.json'}, {o / 'report.md'}")


def main():
    ap = argparse.ArgumentParser(prog="bidbench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo").add_argument("--out", default="out")
    a = sub.add_parser("spec"); a.add_argument("spec")
    a = sub.add_parser("check"); a.add_argument("spec"); a.add_argument("submittal")
    a = sub.add_parser("level"); a.add_argument("spec"); a.add_argument("bids", nargs="+"); a.add_argument("--allowances")
    a = sub.add_parser("risk"); a.add_argument("po_csv"); a.add_argument("schedule_csv"); a.add_argument("--history"); a.add_argument("--as-of")
    x = ap.parse_args()
    if x.cmd == "demo":
        return demo(x.out)
    res = {"spec": lambda: spec.extract_requirements(x.spec),
           "check": lambda: compliance.check(x.spec, x.submittal),
           "level": lambda: bids.level(x.spec, x.bids, x.allowances),
           "risk": lambda: risk.assess(x.po_csv, x.schedule_csv, x.history, x.as_of)}[x.cmd]()
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
