#!/usr/bin/env python3
"""Generates the Rider Auditor PDFs in testdata/docs/ (date-de-test/D02 §1, §3).

- rider_artistx_2027.pdf: the 6-page technical rider, in English, with real tables and selectable text;
- rider_scanat.pdf: the same rider printed and scanned (images only, no text layer): it must give `scanned_pdf`;
- fisa_{venue_ref}.pdf: a 2-page sheet for each tour venue, built from testdata/venues/{venue_ref}.json, the single
  source of the values (no venue rules: they come from `rules_text`).

Run from the repo root: `python3 testdata/scripts/gen_rider_docs.py`. Needs `fpdf2`, `pypdfium2` and `pillow`
(`pip install fpdf2 pypdfium2 pillow`) and the DejaVu Sans font. The output is deterministic.
"""
from __future__ import annotations

import io
import json
import random
import time
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

TESTDATA = Path(__file__).resolve().parent.parent
DOCS = TESTDATA / "docs"
FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/dejavu"), Path("/Library/Fonts")]
FIXED_DATE = datetime(2027, 1, 15, 10, 0, tzinfo=timezone.utc)
VENUES = ["hala-somes", "sala-copou", "arena-tampa", "clubul-bega"]

INPUT_LIST = [  # D02 §1, page 3
    ("1", "Kick", "Shure Beta 91A", ""),
    ("2", "Snare", "Shure SM57", ""),
    ("3", "Hi-hat", "Shure SM81", "band supplies"),
    ("4–5", "Tom 1, Tom 2", "2 × Shure SM57", ""),
    ("6–7", "Overhead L/R", "2 × Shure SM81", "band supplies"),
    ("8", "Bass", "Active DI", ""),
    ("9–10", "Keys L/R", "2 × Active DI", ""),
    ("11", "Guitar", "Shure SM57", ""),
    ("12", "Lead vocal", "Shure KSM9", "short boom"),
    ("13–14", "Backing vocals", "2 × Shure SM58", ""),
    ("15–16", "Playback L/R", "2 × Active DI", ""),
]
BACKLINE = [  # D02 §1, page 6: all supplied by the band
    ("Drum kit Yamaha Recording Custom (22″ kick, 12″ and 16″ toms, 14″ snare)", 1),
    ("Cymbals and drum hardware", 1),
    ("Drum throne", 1),
    ("Guitar amplifier Fender Twin Reverb", 1),
    ("Guitar pedalboard", 1),
    ("Bass amplifier Ampeg SVT-CL", 1),
    ("Bass cabinet Ampeg SVT-810E", 1),
    ("Keyboard Nord Stage 3", 1),
    ("Synthesizer Moog Sub 37", 1),
    ("Keyboard stand K&M", 2),
    ("Playback laptop with RME audio interface", 1),
]


def font_path(name: str) -> Path:
    for d in FONT_DIRS:
        if (d / name).exists():
            return d / name
    raise SystemExit(f"font {name} not found in {FONT_DIRS}")


class Doc(FPDF):
    def __init__(self, footer: str):
        super().__init__(format="A4")
        self.footer_text = footer
        self.add_font("DejaVu", "", font_path("DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", font_path("DejaVuSans-Bold.ttf"))
        self.set_creation_date(FIXED_DATE)
        self.set_margins(20, 20, 20)
        self.set_auto_page_break(False)

    def footer(self):
        self.set_y(-15)
        self.set_font("DejaVu", "", 8)
        self.cell(0, 10, f"{self.footer_text} · page {self.page_no()} of {{nb}}", align="C")

    def h1(self, text: str):
        self.set_font("DejaVu", "B", 18)
        self.multi_cell(0, 10, text)
        self.ln(4)

    def h2(self, text: str):
        self.set_font("DejaVu", "B", 13)
        self.multi_cell(0, 8, text)
        self.ln(2)

    def para(self, text: str, size: int = 11):
        self.set_font("DejaVu", "", size)
        self.multi_cell(0, 6, text)
        self.ln(3)

    def grid(self, header: tuple, rows: list[tuple], widths: tuple):
        self.set_font("DejaVu", "", 10)
        with self.table(col_widths=widths, text_align="LEFT", line_height=7,
                        headings_style=FontFace(emphasis="BOLD")) as table:
            for row in [header, *rows]:
                r = table.row()
                for cell in row:
                    r.cell(str(cell))


def rider() -> bytes:
    pdf = Doc("Artist X · Technical Rider 2027")
    # 1. cover
    pdf.add_page()
    pdf.ln(50)
    pdf.h1("Artist X · Technical Rider 2027 · Ecou Tour")
    pdf.para("This rider is part of the performance contract. Please read it with your production team and "
             "contact us with any questions well before the show day.")
    pdf.h2("Contacts")
    pdf.para("Tour manager: Andrei M., +40 7xx xxx xxx, tm.artistx@exemplu.ro\n"
             "Sound engineer: Vlad C., +40 7xx xxx xxx, sunet.artistx@exemplu.ro")
    # 2. band
    pdf.add_page()
    pdf.h1("The band")
    pdf.para("5 musicians: lead vocal, guitar, bass, keys, drums. The band supplies the items marked «band supplies» "
             "in this rider and the backline listed on page 6.")
    pdf.para("The band travels with its own sound engineer, who mixes front of house and monitors. Please make sure "
             "a house technician who knows the venue system is available from load-in until the end of the show.")
    # 3. input list
    pdf.add_page()
    pdf.h1("Input list")
    pdf.grid(("Ch", "Source", "Mic / DI", "Notes"), INPUT_LIST, (18, 50, 55, 47))
    pdf.ln(6)
    pdf.para("Please provide 1 spare active DI.")
    # 4. monitoring
    pdf.add_page()
    pdf.h1("Monitoring")
    pdf.para("Monitoring: 5 × wedge monitors on 5 separate mixes. 2 × sidefill. 1 × drum fill. "
             "In-ear system (2 stereo mixes): band supplies.")
    # 5. stage and power
    pdf.add_page()
    pdf.h1("Stage and power")
    pdf.para("Stage: min. 10m x 6m. Drum riser: min. 2m x 2m, 40 cm high. Power: 3x 32A CEE on stage left.")
    # 6. stage plot and backline
    pdf.add_page()
    pdf.h1("Stage plot")
    stage_plot(pdf, 20, 45, 170, 85)
    pdf.set_y(140)
    pdf.h2("Backline – band supplies")
    pdf.grid(("#", "Item", "Qty"), [(i, name, qty) for i, (name, qty) in enumerate(BACKLINE, start=1)], (12, 140, 18))
    pdf.alias_nb_pages()
    return bytes(pdf.output())


def stage_plot(pdf: Doc, x: float, y: float, w: float, h: float) -> None:
    """A drawing, not a table: circles and labels only (y grows towards the audience, at the bottom)."""
    pdf.set_font("DejaVu", "", 8)
    pdf.set_draw_color(90, 90, 90)
    spots = [  # label, x, y as fractions of the drawing (0, 0 = upstage left as seen from the audience)
        ("Keys", 0.18, 0.25), ("Drums (riser)", 0.5, 0.18), ("Playback", 0.32, 0.2), ("Bass", 0.3, 0.52),
        ("Lead vocal", 0.5, 0.72), ("Backing vocals", 0.35, 0.72), ("Guitar", 0.78, 0.55),
        ("Wedge 1", 0.5, 0.9), ("Wedge 2", 0.78, 0.75), ("Wedge 3", 0.22, 0.75), ("Wedge 4", 0.1, 0.4),
        ("Wedge 5", 0.5, 0.38), ("Sidefill", 0.04, 0.6), ("Sidefill", 0.96, 0.6), ("Drum fill", 0.62, 0.18),
        ("Power 3x 32A", 0.94, 0.12),
    ]
    for label, fx, fy in spots:
        cx, cy = x + fx * w, y + fy * h
        pdf.ellipse(cx - 3, cy - 3, 6, 6)
        pdf.text(cx - pdf.get_string_width(label) / 2, cy + 7, label)
    pdf.set_font("DejaVu", "B", 9)
    pdf.text(x + w / 2 - 12, y + h + 6, "AUDIENCE")


def venue_sheet(ref: str) -> bytes:
    v = json.loads((TESTDATA / "venues" / f"{ref}.json").read_text(encoding="utf-8"))
    pdf = Doc(f"{v['name']} · Technical sheet")
    pdf.add_page()
    pdf.h1(f"{v['name']}, {v['city']}")
    pdf.para("Technical sheet")
    lines = [f"Capacity: {v['capacity_total']}",
             f"Stage: {fmt(v['stage']['width_m'])} m x {fmt(v['stage']['depth_m'])} m"]
    if v["power_32a_circuits"] is not None:  # D02 §3: the Clubul Bega sheet does not mention power at all
        lines.append(f"Power: {v['power_32a_circuits']} x 32A CEE, stage left")
    c = v["contact"]
    lines.append(f"Production contact: {c['name']}, {c['phone']}, {c['email']}")
    pdf.para("\n".join(lines))
    pdf.add_page()
    pdf.h1("Equipment")
    rows = []
    for e in v["equipment"]:
        spec = e.get("spec")
        rows.append((e["category"], e["item"], e["qty"], f"{fmt(spec['w_m'])} m x {fmt(spec['d_m'])} m" if spec else ""))
    pdf.grid(("Category", "Item", "Qty", "Dimensions"), rows, (35, 70, 20, 45))
    pdf.alias_nb_pages()
    return bytes(pdf.output())


def fmt(x: float) -> str:
    return f"{x:g}"


def scanned(pdf_bytes: bytes) -> bytes:
    """Prints and scans: each page rendered to a slightly rotated, noisy grayscale image, without any text layer."""
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter

    rng = random.Random(2027)
    pages = []
    doc = pdfium.PdfDocument(pdf_bytes)
    for i in range(len(doc)):
        img = doc[i].render(scale=110 / 72).to_pil().convert("L")
        img = img.rotate(rng.uniform(-0.8, 0.8), resample=Image.BICUBIC, expand=False, fillcolor=255)
        noise = Image.effect_noise(img.size, 18).point(lambda p: 255 if p > 140 else 235)
        img = Image.composite(img, noise, img.point(lambda p: 255 if p < 200 else 0)).filter(ImageFilter.GaussianBlur(0.4))
        pages.append(img)
    out = io.BytesIO()
    pages[0].save(out, "PDF", resolution=110, save_all=True, append_images=pages[1:], quality=70,
                  title="rider scanat", creationDate=time.gmtime(FIXED_DATE.timestamp()), modDate=time.gmtime(FIXED_DATE.timestamp()))
    return out.getvalue()


def main() -> None:
    DOCS.mkdir(exist_ok=True)
    rider_pdf = rider()
    (DOCS / "rider_artistx_2027.pdf").write_bytes(rider_pdf)
    (DOCS / "rider_scanat.pdf").write_bytes(scanned(rider_pdf))
    for ref in VENUES:
        (DOCS / f"fisa_{ref}.pdf").write_bytes(venue_sheet(ref))


if __name__ == "__main__":
    main()
