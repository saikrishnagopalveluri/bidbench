"""Acts like an orchestrating agent (e.g. Amber): connects to the BidBench MCP server over stdio and calls each specialist.
Run from the repo root:  python examples/agent_client.py"""
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

A = Path(__file__).resolve().parents[1] / "samples" / "alpha"
P = lambda n: str(A / n)


def show(title, data, keys):
    print(f"\n=== {title} ({data.get('runtime_ms')} ms) ===")
    for k in keys:
        print(f"{k}: {json.dumps(data.get(k), indent=1)[:900]}")


async def main():
    params = StdioServerParameters(command=sys.executable, args=["-m", "bidbench.server"])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            print("Specialists available:", ", ".join(t.name for t in tools))

            async def call(name, args):
                res = await s.call_tool(name, args)
                return json.loads(res.content[0].text)

            spec = await call("extract_spec_requirements", {"spec_path": P("spec_26_23_00.pdf")})
            show("1. Spec reader", spec, ["section", "requirement_count"])
            print("example requirement:", json.dumps(spec["requirements"][7], indent=1))

            comp = await call("check_submittal", {"spec_path": P("spec_26_23_00.pdf"), "submittal_path": P("submittal_bidder_A.pdf")})
            show("2. Submittal compliance (Bidder A)", comp, ["summary", "recommendation", "needs_human_count"])
            for f in comp["findings"]:
                if f["status"] != "complies":
                    src = f["submittal_sources"][0] if f["submittal_sources"] else {}
                    print(f"  {f['requirement_id']} {f['status']:<9} conf {f['confidence']}  {f['reason'][:90]}  "
                          f"[spec p{f['spec_source']['page']} l{f['spec_source']['line']} / submittal p{src.get('page','-')} l{src.get('line','-')}]")

            lev = await call("level_bids", {"spec_path": P("spec_26_23_00.pdf"),
                                            "bid_paths": [P("bid_bidder_A.pdf"), P("bid_bidder_B.pdf"), P("bid_bidder_C.pdf")],
                                            "allowances_csv": P("estimator_allowances.csv")})
            show("3. Bid leveling", lev, ["ranking", "recommendation"])

            pkg = await call("evaluate_package", {"spec_path": P("spec_26_23_00.pdf"),
                                                  "bid_paths": [P("bid_bidder_A.pdf"), P("bid_bidder_B.pdf"), P("bid_bidder_C.pdf")],
                                                  "allowances_csv": P("estimator_allowances.csv"),
                                                  "submittals": {"Bidder A": P("submittal_bidder_A.pdf")},
                                                  "equipment_type": "switchgear", "schedule_csv": P("schedule.csv"),
                                                  "schedule_item": "SWGR-1", "history_csv": P("delivery_history.csv"),
                                                  "as_of": "2026-11-30"})
            print(f"\n=== 4. Package decision ({pkg['runtime_ms']} ms) ===")
            for o in pkg["options"]:
                print(f"  {o['bidder']}: leveled ${o['leveled_price']:,.0f}, P90 arrival {o['forecast']['arrival_p90']}, on time: {o['schedule_ok']}")
            print(json.dumps(pkg["recommendation"], indent=1))

            rk = await call("assess_delivery_risk", {"po_csv": P("po_log.csv"), "schedule_csv": P("schedule.csv"),
                                                     "history_csv": P("delivery_history.csv"), "as_of": "2026-11-30"})
            print(f"\n=== 5. Delivery risk across open orders ({rk['runtime_ms']} ms) ===")
            for i in rk["items"]:
                print(f"  {i['po']} {i['item']:<28} {i['risk']:<8} P50 {i['arrival']['p50']}  P90 {i['arrival']['p90']}  required {i['required_on_site']}")


if __name__ == "__main__":
    asyncio.run(main())
