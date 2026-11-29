# BidBench: procurement specialists Amber can call

BidBench is a suite of **construction procurement specialist agents** served as an **MCP server**. An orchestrating agent such as Kaya's Amber can call each specialist on its own, or chain them. Every answer is JSON and includes three things:
- **sources**: document, page, line and the exact quote
- a **confidence score**
- a **`needs_human` flag** for anything the specialist is not sure about

Built for the **Kaya AI Grand Challenge, Track 03: Vertical Agents (Amber sub-agents)**, Student division, by Team DOT, ICFAI Business School, Hyderabad.

**Demo video (2.5 min):** https://youtu.be/3dIjLlZvEdU (also in this repo as `demo/BidBench_demo.mp4`, built from real output by `tools/make_video.py`)

## The specialists (MCP tools)

| Tool | What it does | Input | Output |
| --- | --- | --- | --- |
| `extract_spec_requirements` | Reads a CSI-format spec section (PDF or text) into requirements | spec | each clause with its id, kind (numeric, standard, NEMA or text), bound (min, max or exact), parsed values with units, and page and line |
| `check_submittal` | **Spec and submittal compliance**: checks supplier product data against the spec, line by line | spec, submittal | each requirement marked complies, deviates, unclear or missing, citing both documents, with a confidence score |
| `level_bids` | **Bid leveling**: lines bids up against the spec's scope | spec, bids, estimator allowances | for each bid: base, adjustments and leveled price, each scope item marked included, excluded, short or not mentioned with evidence, plus exclusions, conditions (escalation, validity) and an award recommendation |
| `forecast_lead_time` | **Lead-time prediction** as a range, from how quoted lead times compared with actual ones | equipment type, quoted range, delivery history | P50 and P90 weeks, slip ratios, the history rows used, and confidence |
| `assess_delivery_risk` | **Schedule and delivery risk** for open purchase orders | PO log, schedule, history | ranked risks: arrival range, days late against total float, and suggested actions |
| `evaluate_package` | Chains the specialists for one package: leveling, then compliance, then a forecast for each bidder, then a decision | all of the above | the bidder that is cheapest among those that arrive on time, with the full trail |

All specialists use the same `source` format (`{document, page, line, quote}`) and the same `confidence` and `needs_human` fields. That lets one specialist's output feed the next: `evaluate_package` feeds leveled prices and compliance results into the delivery forecast.

## Rules it follows

- **Never makes things up.** The specialists only report what is in the documents. Gaps in a bid are priced only from the estimator's allowance sheet; if an allowance is missing, the leveled price is marked as a lower bound and flagged, never guessed. Missing files return an error, not a result.
- **Hands off when unsure.** Wording that differs between spec and submittal (for example tin-plated against silver-plated bus) is marked `unclear` with both quotes and `needs_human: true`. A contract award is always left to a person.
- **No built-in answers.** The rules are generic: CSI structure, unit parsing, min, max and exact bounds, standards, NEMA types, and exclusion and qualification wording. It was built on Project Alpha (switchgear) and tested on Project Beta (a chiller), a package it had never seen; results are below.
- **Logs every call.** Each tool call is appended to `~/.bidbench/calls.jsonl` (tool, arguments, success, time).

## Models, cost and speed

BidBench uses **no AI model and no external API**. It is deterministic parsing and rules in Python, runs fully offline, and costs **$0 per run**. Measured on a laptop: the spec reader takes about 250 ms (opening the PDF), and the other specialists take 25 to 40 ms each. Because nothing leaves the machine, it also covers the "private deployment" case: install and run on a private server with one command.

## Run it

```bash
pip install -e .            # Python 3.10+; depends on mcp (v1) and pymupdf
bidbench demo               # runs every specialist on the sample package and writes out/report.md
bidbench-mcp                # starts the MCP server (stdio)
bidbench-mcp --http         # or streamable HTTP on http://127.0.0.1:8765/mcp
python examples/agent_client.py   # an agent connecting over MCP and calling each specialist
pytest                      # 10 tests, including a real MCP stdio call
```

To add it to an MCP client (for example Claude Desktop), use this config:

```json
{ "mcpServers": { "bidbench": { "command": "bidbench-mcp" } } }
```

## Sample data and how it was made

All sample documents in `samples/` were **written by the team for this project**. The bidders (Bidder A, B, C; Vendor P, Q) and the manufacturer ("Sample Electric Co.") are fictitious and labelled as such. No confidential or client data is used.

- **The spec**: modelled on the public CSI MasterFormat section layout (Part 1 General, Part 2 Products, Part 3 Execution).
- **Ratings and standards**: use common North American conventions (480Y/277 V, kA ratings, UL 1558, IEEE C37.20.1, UL 1066, ANSI C37.13, NEMA 1, AHRI 550/590, ASHRAE 15).
- **Bids, PO log, schedule and delivery history**: invented sample values.
- **Building the PDFs**: `tools/make_samples.py` turns `samples/src/*/` text into the PDFs the specialists read.

## How well it works

- **Project Alpha** (development set): see `examples/demo_output/report.md`. It finds:
  - the 50 kA against 65 kA short-circuit deviation, the missing IEEE C37.20.1 standard, the meter accuracy and the warranty length
  - three wording differences, which it hands to a person
  - that the lowest base bid (Bidder C, $405,000) levels to $458,500
  - that Bidder B ($448,500 leveled) is forecast 78 days late, so the package recommendation is Bidder C for $10,000 more
- **Project Beta** (unseen; answer key written before running): first run with no code changes scored **8 of 9 compliance checks** and **10 of 10 bid-leveling items**, with both leveled prices exact. The miss and a parsing bug, and how they were fixed, are in [`samples/beta/EVAL.md`](samples/beta/EVAL.md).

## Limits

- Specs must follow a numbered CSI-style structure.
- Data sheets must state values as "label: value" lines (scanned images need OCR first).
- Free-text requirements (materials, trip-unit types) are compared by key terms and sent to a person when they differ, rather than judged.
- Lead-time ranges are only as good as the delivery history supplied; with fewer than 4 past deliveries of a type, the range is widened and confidence lowered.

**Next:**
- an optional local open-weight model to read free-text clauses and scanned data sheets, kept behind the same cited-source contract
- vendor pre-qualification
- product-equivalent discovery

## Team

Team DOT, ICFAI Business School, Hyderabad (Student division): Veluri Sai Krishna Gopal, Ashish Bommera.

MIT licence.
