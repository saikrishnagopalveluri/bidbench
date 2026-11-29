"""Builds the sample PDFs in samples/<package>/ from the text sources in samples/src/<package>/.
Every sample document was written for this project; bidders, manufacturer and models are fictitious."""
import shutil
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]


def to_pdf(src: Path, dst: Path) -> None:
    doc = pymupdf.open()
    for chunk in src.read_text(encoding="utf-8").split("<<<PAGE>>>"):
        page = doc.new_page(width=612, height=792)
        rect = pymupdf.Rect(54, 54, 558, 738)
        text = "\n".join(l for l in chunk.strip("\n").splitlines())
        page.insert_textbox(rect, text, fontsize=10.5, fontname="helv", lineheight=1.35)
        page.insert_text((54, 770), f"{src.stem}  -  sample document written for the BidBench demo", fontsize=7, color=(0.45, 0.45, 0.45))
    doc.save(dst)


for pkg in (ROOT / "samples" / "src").iterdir():
    out = ROOT / "samples" / pkg.name
    out.mkdir(exist_ok=True)
    for f in pkg.iterdir():
        if f.suffix == ".txt":
            to_pdf(f, out / (f.stem + ".pdf"))
        else:
            shutil.copy(f, out / f.name)
    print("built", out)
