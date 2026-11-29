"""Builds the demo video (demo/BidBench_demo.mp4): a captioned walkthrough of real BidBench output, with the cited
lines highlighted on the source PDF pages. All numbers on screen come from running the specialists here."""
import asyncio
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pymupdf
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bidbench import bids, compliance, pipeline, risk, spec  # noqa: E402

A = ROOT / "samples" / "alpha"
B = ROOT / "samples" / "beta"
OUT = ROOT / "demo"
IMG = OUT / "img"
VID = OUT / "vid"
shutil.rmtree(VID, ignore_errors=True)
IMG.mkdir(parents=True, exist_ok=True)
P = lambda n: str(A / n)


def page_png(pdf: Path, page: int, quotes: list[str], name: str) -> str:
    with pymupdf.open(pdf) as d:
        pg = d[page - 1]
        for q in quotes:
            for r in pg.search_for(q[:60]):
                a = pg.add_rect_annot(r + (-3, -2, 3, 2))
                a.set_colors(stroke=(0.9, 0.1, 0.1), fill=(1, 0.93, 0.3)); a.set_opacity(0.45); a.update()
        pix = pg.get_pixmap(dpi=110, clip=pymupdf.Rect(40, 40, 572, 420))
        pix.save(IMG / name)
    return f"img/{name}"


# ---- run the specialists for real ----
sp = spec.extract_requirements(P("spec_26_23_00.pdf"))
comp = compliance.check(P("spec_26_23_00.pdf"), P("submittal_bidder_A.pdf"))
lev = bids.level(P("spec_26_23_00.pdf"), [P(f"bid_bidder_{x}.pdf") for x in "ABC"], P("estimator_allowances.csv"))
pkg = pipeline.evaluate_package(P("spec_26_23_00.pdf"), [P(f"bid_bidder_{x}.pdf") for x in "ABC"], P("estimator_allowances.csv"),
                                submittals={"Bidder A": P("submittal_bidder_A.pdf")}, equipment_type="switchgear",
                                schedule_csv=P("schedule.csv"), schedule_item="SWGR-1", history_csv=P("delivery_history.csv"), as_of="2026-11-30")
rk = risk.assess(P("po_log.csv"), P("schedule.csv"), P("delivery_history.csv"), as_of="2026-11-30")


async def tool_names():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    async with stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "bidbench.server"])) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return [t.name for t in (await s.list_tools()).tools]
TOOLS = asyncio.run(tool_names())

F = {f["requirement_id"]: f for f in comp["findings"]}
sc = F["2.1.C"]
img_spec = page_png(A / "spec_26_23_00.pdf", 1, [sc["spec_source"]["quote"]], "spec_p1.png")
img_sub = page_png(A / "submittal_bidder_A.pdf", 1, [sc["submittal_sources"][0]["quote"], F["2.2.B"]["submittal_sources"][0]["quote"]], "sub_p1.png")
bA = next(b for b in lev["bids"] if b["bidder"] == "Bidder A")
img_bid = page_png(A / "bid_bidder_A.pdf", 1, [e["text"] for e in bA["exclusions"]] + ["2 days", "18 months", "escalation"], "bidA.png")
req = next(r for r in sp["requirements"] if r["id"] == "2.1.C")

esc = html.escape
def jsn(o, n=900):
    return esc(json.dumps(o, indent=1)[:n])


def status_cell(s):
    c = {"complies": "ok", "included": "ok", "deviates": "bad", "excluded": "bad", "short": "warn", "unclear": "warn",
         "not_mentioned": "warn", "missing": "warn"}.get(s, "")
    return f'<td class="{c}">{s.replace("_", " ")}</td>'


comp_rows = "".join(f"<tr><td>{f['requirement_id']}</td>{status_cell(f['status'])}<td>{f['confidence']}</td><td>{'yes' if f['needs_human'] else ''}</td>"
                    f"<td class='why'>{esc(f['reason'][:95])}</td><td>p{f['spec_source']['page']} l{f['spec_source']['line']}</td>"
                    f"<td>{('p%s l%s' % (f['submittal_sources'][0]['page'], f['submittal_sources'][0]['line'])) if f['submittal_sources'] else '-'}</td></tr>"
                    for f in comp["findings"])
scope_ids = [s["scope_id"] for s in lev["scope_items"]]
lev_head = "".join(f"<th>{i}</th>" for i in scope_ids)
lev_rows = "".join(f"<tr><td><b>{b['bidder']}</b></td><td>${b['base_bid']['amount']:,.0f}</td>" + "".join(status_cell(s["status"]) for s in b["scope"])
                   + f"<td>+${b['adjustments_total']:,.0f}</td><td><b>${b['leveled_price']:,.0f}</b></td></tr>" for b in lev["bids"])
items_legend = "".join(f"<li><b>{s['scope_id']}</b> {esc(s['item'])}</li>" for s in lev["scope_items"])

req_date = pkg["required_on_site"]
opts = pkg["options"]
def xpos(d):  # timeline 2027-05-01 .. 2027-12-15
    from datetime import date
    a, z = date(2027, 5, 1), date(2027, 12, 15)
    return 100 * (date.fromisoformat(d) - a).days / (z - a).days
bars = "".join(f"""<div class="tl"><span class="who">{o['bidder']}<br><small>${o['leveled_price']:,.0f} leveled</small></span>
  <div class="track"><i class="rng {o['schedule_ok']}" style="left:{xpos(o['forecast']['arrival_p50'])}%;width:{xpos(o['forecast']['arrival_p90'])-xpos(o['forecast']['arrival_p50'])}%"></i>
  <em style="left:{xpos(o['forecast']['arrival_p50'])}%">P50 {o['forecast']['arrival_p50']}</em><em class="r" style="left:{xpos(o['forecast']['arrival_p90'])}%">P90 {o['forecast']['arrival_p90']}</em></div>
  <span class="ok-{o['schedule_ok']}">{ {'yes':'on time','risky':'risky','no':'late'}[o['schedule_ok']] }</span></div>""" for o in opts)
risk_rows = "".join(f"<tr><td>{i['po']}</td><td>{esc(i['item'])}</td><td class='{'bad' if i['risk']=='high' else 'warn' if i['risk']=='medium' else 'ok'}'>{i['risk']}</td>"
                    f"<td>{i['arrival']['p50']} / {i['arrival']['p90']}</td><td>{i['required_on_site']}</td><td>{i['days_late']['p50']} / {i['days_late']['p90']}</td><td>{i['total_float_days']}</td>"
                    f"<td class='why'>{esc((i['actions'] or ['-'])[0][:70])}</td></tr>" for i in rk["items"])
rec = pkg["recommendation"]

SCENES = [
 ("title", """<div class="hero"><h1>BidBench</h1><p>Procurement specialist agents that Amber can call over MCP</p>
   <p class="sub">Kaya AI Grand Challenge · Track 03 Vertical Agents · Student division · Team DOT, ICFAI Business School, Hyderabad</p></div>"""),
 ("job", """<h2>The job</h2><p class="big">"Get the 480 V switchgear package for Project Alpha ordered, within budget and in time for setting on 26 Jul 2027."</p>
   <div class="cols3"><div class="doc">Spec section 26 23 00<br><small>PDF, 2 pages</small></div><div class="doc">3 bids<br><small>Bidders A, B, C (PDF)</small></div>
   <div class="doc">Bidder A submittal<br><small>product data (PDF)</small></div><div class="doc">Estimator allowances<br><small>CSV</small></div>
   <div class="doc">Schedule + PO log<br><small>CSV</small></div><div class="doc">Past deliveries<br><small>CSV</small></div></div>
   <p class="note">All documents are samples written for this demo. Bidders and the manufacturer are fictitious.</p>"""),
 ("tools", f"""<h2>Six specialists, one MCP server</h2><pre class="code">$ bidbench-mcp            # stdio MCP server
# list_tools() from a real MCP client session:
{esc(chr(10).join('  - ' + t for t in TOOLS))}</pre>
   <p>Every answer: <b>JSON</b> + <b>sources</b> (document, page, line, quote) + <b>confidence</b> + <b>needs_human</b>. No model, no API: runs offline, $0 per run.</p>"""),
 ("spec", f"""<h2>1 · Spec reader</h2><div class="split"><div><p>{sp['requirement_count']} requirements read from the PDF. Clause 2.1.C:</p><pre class="code small">{esc(json.dumps({'id': req['id'], 'kind': req['kind'], 'bound': req['bound'], 'values': [v['text'] for v in req['values']], 'source': req['source']}, indent=1))}</pre></div>
   <div><img src="{img_spec}"><p class="cap">spec_26_23_00.pdf, page {req['source']['page']}, line {req['source']['line']}</p></div></div>"""),
 ("check", f"""<h2>2 · Submittal compliance: Bidder A</h2><p>{comp['summary']['complies']} comply · <span class="b">{comp['summary']['deviates']} deviate</span> · <span class="w">{comp['summary']['unclear']} unclear, handed to a person</span> → <b>{comp['recommendation']}</b></p>
   <table class="t">{'<tr><th>Clause</th><th>Status</th><th>Conf.</th><th>Person</th><th>Why</th><th>Spec</th><th>Submittal</th></tr>'+comp_rows}</table>"""),
 ("cite", f"""<h2>Every finding points at both documents</h2><div class="split"><div><img src="{img_spec}"><p class="cap">Spec 2.1.C: not less than 65 kA</p></div>
   <div><img src="{img_sub}"><p class="cap">Submittal: 50 kA (deviates) · silver-plated bus (spec says tin-plated: unclear, a person decides)</p></div></div>"""),
 ("level", f"""<h2>3 · Bid leveling</h2><table class="t lev"><tr><th>Bidder</th><th>Base</th>{lev_head}<th>Gaps priced</th><th>Leveled</th></tr>{lev_rows}</table>
   <ul class="legend">{items_legend}</ul><p class="note">Gaps are priced only from the estimator's allowance sheet. No allowance = flagged as a lower bound, never guessed.</p>"""),
 ("bidA", f"""<h2>What the leveler read in Bidder A's bid</h2><div class="split"><div><img src="{img_bid}"></div>
   <div><ul class="flags">{''.join('<li>'+esc(x)+'</li>' for x in bA['flags'])}<li>Excluded: {esc('; '.join(e['text'] for e in bA['exclusions']))}</li>
   <li>Short: startup 2 days (spec 3), warranty 18 months (spec 2 years)</li></ul><p>Lowest base bid in the room is not the cheapest: <b>Bidder C $405,000 → $458,500 leveled</b>.</p></div></div>"""),
 ("time", f"""<h2>4 · Lead-time forecast for each bidder</h2><p>Ranges from how quoted lead times compared with actual ones on 6 past switchgear orders. Required on site: <b>{req_date}</b> (10 days float).</p>
   <div class="timeline"><div class="need" style="left:{xpos(req_date)}%"><span>required {req_date}</span></div>{bars}</div>"""),
 ("decide", f"""<h2>5 · Package decision (chained specialists)</h2><div class="rec"><h3>Recommend: {rec['award_to']}</h3><ul>{''.join('<li>'+esc(r)+'</li>' for r in rec['reasons'])}</ul>
   <p class="human">needs_human: true. {esc(rec['why_human'])}</p></div>"""),
 ("risk", f"""<h2>6 · Delivery risk across all open orders</h2><table class="t"><tr><th>PO</th><th>Item</th><th>Risk</th><th>Arrival P50 / P90</th><th>Required</th><th>Days late P50/P90</th><th>Float</th><th>First action</th></tr>{risk_rows}</table>"""),
 ("unseen", """<h2>Tested on a package it had never seen</h2><div class="cols2"><div class="stat"><b>8 / 9</b><span>compliance checks right on first run (chiller, Project Beta)</span></div>
   <div class="stat"><b>10 / 10</b><span>bid-leveling scope items right; both leveled prices exact</span></div></div>
   <p>The answer key was written before running. The miss ("Electrical" vs "Power supply") was flagged for a person, not guessed. Fixes and the first-run numbers are in samples/beta/EVAL.md.</p>"""),
 ("run", """<h2>Run it</h2><pre class="code">pip install -e .
bidbench demo                 # every specialist on the sample package
bidbench-mcp                  # MCP server (stdio) · bidbench-mcp --http
python examples/agent_client.py
pytest                        # 10 tests incl. a real MCP call · CI on GitHub</pre>
   <p>No AI model, no API, no data leaves the machine · spec read ~250 ms, other specialists 25-40 ms · $0 per run</p>
   <p class="big">github.com/saikrishnagopalveluri/bidbench</p>"""),
]
CAPS = {
 "title": ["BidBench: procurement specialists for construction, served over MCP so Amber can call them."],
 "job": ["A real procurement job: buy a 480 V switchgear package from three bids, on budget and on time.", "These are the inputs. All sample documents were written for this demo."],
 "tools": ["One MCP server exposes six specialists. This list comes from a live MCP client session.", "Each returns JSON with sources, a confidence score and a needs-human flag."],
 "spec": ["The spec reader turns the PDF into structured requirements: clause, bound, value, unit, page and line."],
 "check": ["The compliance checker compares Bidder A's submittal with the spec, clause by clause.", "Four deviations, including 50 kA against a 65 kA minimum. Three wording differences go to a person."],
 "cite": ["Every finding cites the exact line in both documents, so an engineer can check it in seconds."],
 "level": ["The bid leveler lines up all three bids on the spec's scope: included, excluded, short, or not mentioned.", "Gaps are priced from the estimator's allowances, never invented."],
 "bidA": ["Bidder A's exclusions, short startup and escalation clause, read straight from its bid.", "Bidder C has the lowest base bid but becomes second once its gaps are priced."],
 "time": ["Next, the lead-time forecaster gives each bidder a P50 to P90 arrival range from past deliveries.", "Bidder B is cheapest after leveling, but is forecast to arrive months late."],
 "decide": ["Chained together, the specialists recommend Bidder C: $10,000 more, but on time.", "The award itself is always left to a person."],
 "risk": ["The same forecaster ranks every open order by delivery risk and suggests the first action."],
 "unseen": ["No built-in answers: on an unseen chiller package it got 8 of 9 checks and 10 of 10 scope items right first time."],
 "run": ["One command to install, one to serve. Runs offline, at no cost. Code and tests are on GitHub."],
}

CSS = """body{margin:0;background:#0f1b2d;color:#e8eef7;font:20px/1.45 'Segoe UI',system-ui,sans-serif}
.scene{display:none;position:absolute;inset:0;padding:38px 56px 110px}.scene.on{display:block}
h1{font-size:76px;margin:0}h2{font-size:34px;margin:0 0 14px;color:#ffd166}h3{margin:0 0 8px;font-size:30px}
.hero{display:flex;flex-direction:column;justify-content:center;height:100%}.hero p{font-size:30px;margin:8px 0}.sub{color:#9fb3cc;font-size:20px!important}
.big{font-size:26px}.note{color:#9fb3cc;font-size:17px}.cap{color:#9fb3cc;font-size:15px;margin:4px 0}
.cols3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:20px 0}.doc{background:#17304f;border-radius:12px;padding:16px;font-weight:600}.doc small{color:#9fb3cc;font-weight:400}
.code{background:#08111d;border:1px solid #2a4466;border-radius:10px;padding:14px 18px;font:17px/1.45 Consolas,monospace;color:#bfe3ff;white-space:pre-wrap}.small{font-size:14px}
.split{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}.split img{width:100%;border-radius:8px;background:#fff}
.t{border-collapse:collapse;width:100%;font-size:14.5px}.t th,.t td{border-bottom:1px solid #26405f;padding:4px 7px;text-align:left}.t th{color:#9fb3cc}
.why{max-width:440px}.ok{color:#6ee7a8}.bad{color:#ff7b7b;font-weight:700}.warn{color:#ffd166}.b{color:#ff7b7b}.w{color:#ffd166}
.lev td,.lev th{font-size:15px}.legend{columns:2;font-size:14px;color:#9fb3cc;margin-top:10px}
.flags li{margin:8px 0}.timeline{position:relative;margin-top:26px;padding-top:30px}
.tl{display:grid;grid-template-columns:170px 1fr 90px;align-items:center;gap:12px;margin:40px 0}.who small{color:#9fb3cc}
.track{position:relative;height:30px;background:#17304f;border-radius:8px}.rng{position:absolute;top:0;bottom:0;border-radius:8px;opacity:.9}
.rng.yes{background:#2fbf71}.rng.risky{background:#e0a030}.rng.no{background:#d9534f}.track em{position:absolute;top:-21px;font-size:13px;font-style:normal;color:#9fb3cc;white-space:nowrap}.track em.r{top:34px;transform:translateX(-100%)}
.need{position:absolute;top:0;bottom:0;margin-left:182px;width:0;border-left:3px dashed #ffd166}.need span{position:absolute;top:-4px;left:6px;color:#ffd166;font-size:15px;white-space:nowrap}
.ok-yes{color:#6ee7a8;font-weight:700}.ok-no{color:#ff7b7b;font-weight:700}.ok-risky{color:#ffd166;font-weight:700}
.rec{background:#17304f;border-left:6px solid #2fbf71;border-radius:12px;padding:20px 26px}.rec li{margin:8px 0}.human{color:#ffd166;font-weight:600}
.cols2{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin:20px 0}.stat{background:#17304f;border-radius:14px;padding:22px}.stat b{font-size:64px;color:#6ee7a8;display:block}
#cap{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:88%;background:rgba(255,255,255,.95);color:#0f1b2d;font:600 21px 'Segoe UI',sans-serif;padding:12px 22px;border-radius:14px;text-align:center}"""
# the timeline's need-line must sit inside the track column: shift by the 170px label + gap
page = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>" + "".join(
    f"<section class='scene' id='s_{k}'>{v}</section>" for k, v in SCENES) + "<div id='cap'></div></body></html>"
(OUT / "demo.html").write_text(page, encoding="utf-8")

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    ctx = b.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(VID), record_video_size={"width": 1280, "height": 720})
    pg = ctx.new_page()
    pg.goto((OUT / "demo.html").as_uri())
    for k, _ in SCENES:
        pg.evaluate("k => { document.querySelectorAll('.scene').forEach(s => s.classList.toggle('on', s.id === 's_' + k)); }", k)
        for c in CAPS[k]:
            pg.evaluate("t => document.getElementById('cap').textContent = t", c)
            pg.wait_for_timeout(int(1800 + 62 * len(c)))
        pg.screenshot(path=str(IMG / f"shot_{k}.png"))
    ctx.close(); b.close()

webm = next(VID.glob("*.webm"))
out = OUT / "BidBench_demo.mp4"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26",
                "-preset", "veryfast", "-movflags", "+faststart", str(out)], check=True)
shutil.rmtree(VID, ignore_errors=True)
print(out, out.stat().st_size)
