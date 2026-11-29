"""BidBench MCP server: each specialist is a tool another agent (such as Amber) can call on its own.

Run:  bidbench-mcp            (stdio, for MCP clients such as Claude Desktop or an agent framework)
      bidbench-mcp --http     (streamable HTTP on http://127.0.0.1:8765/mcp)
"""
from __future__ import annotations

import sys
import time

from mcp.server.fastmcp import FastMCP

from . import bids, compliance, pipeline, risk, spec
from .audit import log_call

mcp = FastMCP("bidbench", log_level="WARNING", instructions=(
    "Construction procurement specialists. Every answer is JSON with sources (document, page, line, quote), "
    "a confidence score and a needs_human flag. Pass file paths readable by this server (PDF, .txt/.md, .csv). "
    "When needs_human is true, show the item to a person instead of acting on it."))


def _run(name: str, fn, **kw):
    t0 = time.perf_counter()
    try:
        out = fn(**kw)
        log_call(name, kw, ok=True, ms=(time.perf_counter() - t0) * 1000)
        out["runtime_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        out["model"] = "none: deterministic parsing and rules, runs locally, $0 per run"
        return out
    except FileNotFoundError as e:
        log_call(name, kw, ok=False, ms=(time.perf_counter() - t0) * 1000)
        return {"error": "file_not_found", "detail": str(e), "needs_human": True}
    except Exception as e:  # report, never invent a result
        log_call(name, kw, ok=False, ms=(time.perf_counter() - t0) * 1000)
        return {"error": type(e).__name__, "detail": str(e)[:300], "needs_human": True}


@mcp.tool()
def extract_spec_requirements(spec_path: str) -> dict:
    """Read a specification section (CSI format, PDF or text) into structured requirements, each with its clause id,
    kind (numeric/standard/nema/text), bound (min/max/exact), values and page/line source."""
    return _run("extract_spec_requirements", spec.extract_requirements, spec_path=spec_path)


@mcp.tool()
def check_submittal(spec_path: str, submittal_path: str) -> dict:
    """Check a supplier submittal (product data) against the spec. Each requirement is marked complies, deviates,
    unclear or missing, citing the spec clause and the submittal line, with a confidence score."""
    return _run("check_submittal", compliance.check, spec_path=spec_path, submittal_path=submittal_path)


@mcp.tool()
def level_bids(spec_path: str, bid_paths: list[str], allowances_csv: str | None = None) -> dict:
    """Line bids up on the spec's scope (execution items and warranty). Finds exclusions, short scope and conditions,
    prices gaps with the estimator's allowances (never invented), and recommends an award for a person to approve."""
    return _run("level_bids", bids.level, spec_path=spec_path, bid_paths=bid_paths, allowances_csv=allowances_csv)


@mcp.tool()
def forecast_lead_time(equipment_type: str, quoted_min_weeks: float, quoted_max_weeks: float,
                       history_csv: str | None = None) -> dict:
    """Realistic lead-time range (P50 and P90 weeks) from how quoted lead times compared with actual ones in the
    supplied delivery history (equipment_type, quoted_lead_weeks, actual_lead_weeks)."""
    return _run("forecast_lead_time", risk.forecast_lead_time, equipment_type=equipment_type,
                quoted_min=quoted_min_weeks, quoted_max=quoted_max_weeks, history_csv=history_csv)


@mcp.tool()
def assess_delivery_risk(po_csv: str, schedule_csv: str, history_csv: str | None = None, as_of: str | None = None,
                         buffer_days: int = 14) -> dict:
    """Rank purchase orders by delivery risk against the schedule: forecast arrival range, days late at P50/P90
    against total float, and suggested actions."""
    return _run("assess_delivery_risk", risk.assess, po_csv=po_csv, schedule_csv=schedule_csv, history_csv=history_csv,
                as_of=as_of, buffer_days=buffer_days)


@mcp.tool()
def evaluate_package(spec_path: str, bid_paths: list[str], allowances_csv: str | None = None,
                     submittals: dict[str, str] | None = None, equipment_type: str = "",
                     schedule_csv: str | None = None, schedule_item: str | None = None, need_date: str | None = None,
                     history_csv: str | None = None, approval_weeks: float = 3, as_of: str | None = None) -> dict:
    """Run the specialists together for one package: level the bids, check submittals, forecast each bidder's arrival
    against the schedule, and recommend the bidder that is cheapest among those that arrive in time."""
    return _run("evaluate_package", pipeline.evaluate_package, spec_path=spec_path, bid_paths=bid_paths,
                allowances_csv=allowances_csv, submittals=submittals, equipment_type=equipment_type,
                schedule_csv=schedule_csv, schedule_item=schedule_item, need_date=need_date, history_csv=history_csv,
                approval_weeks=approval_weeks, as_of=as_of)


def main():
    if "--http" in sys.argv:
        mcp.settings.port = 8765
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
