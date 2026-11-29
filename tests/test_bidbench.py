import asyncio
import json
import sys
from pathlib import Path

from bidbench import bids, compliance, pipeline, risk, spec
from bidbench.units import parse_quantities

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "samples" / "alpha"
B = ROOT / "samples" / "beta"


def s(p):
    return str(p)


def test_units():
    q = parse_quantities("480Y/277 V, 60 Hz, 65 kA rms, 2 years, 0.2 %, 8 hours")
    assert [(x.value, x.unit) for x in q] == [(480, "V"), (277, "V"), (60, "Hz"), (65, "kA"), (24, "month"), (0.2, "%"), (8, "hour")]
    assert parse_quantities("R-514A and R-134a") == []


def test_spec_requirements_have_sources():
    r = spec.extract_requirements(s(A / "spec_26_23_00.pdf"))
    ids = [x["id"] for x in r["requirements"]]
    assert "2.1.C" in ids and "3.4.A" in ids
    c = next(x for x in r["requirements"] if x["id"] == "2.1.C")
    assert c["bound"] == "min" and c["source"]["page"] == 1 and "65 kA" in c["source"]["quote"]


def test_submittal_deviations_found_and_cited():
    r = compliance.check(s(A / "spec_26_23_00.pdf"), s(A / "submittal_bidder_A.pdf"))
    st = {f["requirement_id"]: f for f in r["findings"]}
    assert st["2.1.C"]["status"] == "deviates" and "50 kA" in st["2.1.C"]["reason"]
    assert st["2.4.A"]["status"] == "deviates"
    assert st["2.2.B"]["needs_human"]          # tin vs silver plating: an engineer decides
    for f in r["findings"]:
        assert 0 <= f["confidence"] <= 0.95
        assert f["spec_source"]["page"] >= 1


def test_bid_leveling_prices_gaps_from_allowances_only():
    r = bids.level(s(A / "spec_26_23_00.pdf"), [s(A / f"bid_bidder_{x}.pdf") for x in "ABC"], s(A / "estimator_allowances.csv"))
    by = {b["bidder"]: b for b in r["bids"]}
    assert by["Bidder B"]["leveled_price"] == 448500
    assert by["Bidder C"]["leveled_price"] == 405000 + 9000 + 14000 + 3000 + 21000 + 6500
    assert r["recommendation"]["needs_human"] is True
    assert any("escalation" in f for f in by["Bidder A"]["flags"])


def test_no_allowance_means_flag_not_a_made_up_number():
    r = bids.level(s(A / "spec_26_23_00.pdf"), [s(A / "bid_bidder_A.pdf")], None)
    b = r["bids"][0]
    assert b["leveled_price"] == 412000 and b["needs_human"]
    assert any("lower bound" in f for f in b["flags"])


def test_forecast_gives_range_and_lowers_confidence_with_little_history():
    f = risk.forecast_lead_time("switchgear", 26, 30, s(A / "delivery_history.csv"))
    assert f["p90_weeks"] > f["p50_weeks"] > 0 and f["confidence"] == 0.8
    g = risk.forecast_lead_time("chiller", 20, 24, s(A / "delivery_history.csv"))
    assert g["confidence"] < f["confidence"] and g["needs_human"]


def test_package_trades_cost_against_schedule():
    r = pipeline.evaluate_package(s(A / "spec_26_23_00.pdf"), [s(A / f"bid_bidder_{x}.pdf") for x in "ABC"],
                                  s(A / "estimator_allowances.csv"), equipment_type="switchgear",
                                  schedule_csv=s(A / "schedule.csv"), schedule_item="SWGR-1",
                                  history_csv=s(A / "delivery_history.csv"), as_of="2026-11-30")
    assert r["recommendation"]["award_to"] == "Bidder C"
    assert any("Bidder B is cheaper" in x for x in r["recommendation"]["reasons"])


def test_unseen_package_matches_answer_key():
    exp = json.loads((B / "expected.json").read_text())
    c = compliance.check(s(B / "spec_23_64_16.pdf"), s(B / "submittal_vendor_P.pdf"))
    good = sum(f["status"] in exp["compliance"][f["requirement_id"]].split("_or_") for f in c["findings"])
    assert good >= 8
    lv = bids.level(s(B / "spec_23_64_16.pdf"), [s(B / "bid_vendor_P.pdf"), s(B / "bid_vendor_Q.pdf")], s(B / "allowances.csv"))
    for b in lv["bids"]:
        assert b["leveled_price"] == exp["leveled_price"][b["bidder"]]


def test_missing_file_is_reported_not_invented():
    from bidbench.server import check_submittal
    out = check_submittal("nope.pdf", "nope2.pdf")
    assert out["error"] == "file_not_found" and out["needs_human"]


def test_mcp_server_over_stdio():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "bidbench.server"])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as sess:
                await sess.initialize()
                names = {t.name for t in (await sess.list_tools()).tools}
                assert {"extract_spec_requirements", "check_submittal", "level_bids", "forecast_lead_time",
                        "assess_delivery_risk", "evaluate_package"} <= names
                res = await sess.call_tool("check_submittal", {"spec_path": s(A / "spec_26_23_00.pdf"),
                                                               "submittal_path": s(A / "submittal_bidder_A.pdf")})
                data = json.loads(res.content[0].text)
                assert data["summary"]["deviates"] == 4
    asyncio.run(go())
