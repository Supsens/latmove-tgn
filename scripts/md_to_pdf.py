"""Render docs/literature_review.md to a printable PDF with clickable links."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

ROOT = Path(__file__).resolve().parents[1]
MD = ROOT / "docs" / "literature_review.md"
OUT = ROOT / "docs" / "literature_review.pdf"
HEADER_LABEL = "Literature review  ·  Temporal graph IDS (LANL + TGN)"
SUBTITLE = "Related-work notes for the LANL temporal-graph IDS project"
FONT = Path(r"C:\Windows\Fonts\segoeui.ttf")
FONT_B = Path(r"C:\Windows\Fonts\segoeuib.ttf")
FONT_I = Path(r"C:\Windows\Fonts\segoeuii.ttf")
FONT_M = Path(r"C:\Windows\Fonts\consola.ttf")


class PDF(FPDF):
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Body", size=9)
        self.set_text_color(110, 110, 110)
        self.cell(0, 8, HEADER_LABEL, align="L")
        self.ln(12)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Body", size=9)
        self.set_text_color(120, 120, 120)
        self.cell(0, 8, str(self.page_no()), align="C")


def inline(pdf: PDF, text: str, size: int = 11) -> None:
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))", text)
    for p in parts:
        if not p:
            continue
        if p.startswith("**") and p.endswith("**"):
            pdf.set_font("BodyBold", size=size)
            pdf.write(6, p[2:-2])
            pdf.set_font("Body", size=size)
        elif p.startswith("`") and p.endswith("`"):
            pdf.set_font("Mono", size=size - 1)
            pdf.write(6, p[1:-1])
            pdf.set_font("Body", size=size)
        elif p.startswith("[") and "](" in p:
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", p)
            if m:
                pdf.set_text_color(30, 90, 160)
                pdf.set_font("Body", size=size)
                pdf.write(6, m.group(1), link=m.group(2))
                pdf.set_text_color(30, 30, 30)
            else:
                pdf.write(6, p)
        else:
            pdf.set_font("Body", size=size)
            pdf.set_text_color(30, 30, 30)
            pdf.write(6, p)


def main() -> None:
    global MD, OUT, HEADER_LABEL, SUBTITLE
    if len(sys.argv) >= 2:
        MD = Path(sys.argv[1])
        OUT = Path(sys.argv[2]) if len(sys.argv) >= 3 else MD.with_suffix(".pdf")
        HEADER_LABEL = MD.stem.replace("_", " ")
        SUBTITLE = ""
    raw = MD.read_text(encoding="utf-8")
    pdf = PDF(format="A4", unit="mm")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_font("Body", "", str(FONT))
    pdf.add_font("BodyBold", "", str(FONT_B if FONT_B.exists() else FONT))
    pdf.add_font("BodyItalic", "", str(FONT_I if FONT_I.exists() else FONT))
    pdf.add_font("Mono", "", str(FONT_M if FONT_M.exists() else FONT))
    pdf.add_page()
    pdf.set_text_color(30, 30, 30)

    lines = raw.splitlines()
    i = 0
    in_code = False
    code_buf: list[str] = []
    table_buf: list[str] = []

    def flush_table() -> None:
        rows = []
        for row in table_buf:
            if re.match(r"^\|?\s*:?-{2,}", row.replace("|", " ").strip() or "x"):
                if set(row.replace("|", "").replace(" ", "").replace(":", "")) <= {"-"}:
                    continue
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            if cells:
                rows.append(cells)
        if not rows:
            return
        ncols = max(len(r) for r in rows)
        usable = pdf.w - pdf.l_margin - pdf.r_margin
        # wider last columns
        widths = [usable / ncols] * ncols
        pdf.set_font("Body", size=8)
        for r_i, row in enumerate(rows):
            while len(row) < ncols:
                row.append("")
            h = 7
            # estimate height
            for c, w in zip(row, widths):
                h = max(h, 4 + 3.2 * (1 + pdf.get_string_width(c) // max(w - 2, 8)))
            h = min(h, 22)
            if pdf.get_y() + h > pdf.h - 20:
                pdf.add_page()
            x0 = pdf.l_margin
            y0 = pdf.get_y()
            for c, w in zip(row, widths):
                pdf.set_xy(x0, y0)
                if r_i == 0:
                    pdf.set_fill_color(240, 238, 234)
                    pdf.set_font("BodyBold", size=8)
                else:
                    pdf.set_fill_color(255, 255, 255)
                    pdf.set_font("Body", size=8)
                pdf.rect(x0, y0, w, h, style="DF")
                pdf.set_xy(x0 + 1.2, y0 + 1)
                pdf.multi_cell(w - 2.4, 3.4, c.replace("**", ""), align="L")
                x0 += w
            pdf.set_y(y0 + h)
        pdf.ln(3)

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            if not in_code:
                in_code = True
                code_buf = []
            else:
                in_code = False
                pdf.set_font("Mono", size=7.5)
                pdf.set_fill_color(245, 244, 241)
                block = "\n".join(code_buf)
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 4, block, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
                pdf.ln(2)
            i += 1
            continue
        if in_code:
            code_buf.append(line)
            i += 1
            continue
        if line.strip().startswith("|"):
            table_buf.append(line)
            i += 1
            if i >= len(lines) or not lines[i].strip().startswith("|"):
                flush_table()
                table_buf = []
            continue
        if line.strip() == "---":
            pdf.ln(2)
            pdf.set_draw_color(200, 200, 198)
            pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
            pdf.ln(4)
            i += 1
            continue
        if line.startswith("# "):
            pdf.set_xy(pdf.l_margin, pdf.get_y())
            pdf.set_font("BodyBold", size=18)
            pdf.multi_cell(pdf.epw, 8, line[2:].strip(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            if SUBTITLE:
                pdf.set_xy(pdf.l_margin, pdf.get_y() + 1)
                pdf.set_font("Body", size=10)
                pdf.set_text_color(90, 90, 90)
                pdf.multi_cell(pdf.epw, 5, SUBTITLE, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
                pdf.set_text_color(30, 30, 30)
            pdf.ln(3)
            i += 1
            continue
        if line.startswith("## "):
            pdf.ln(3)
            pdf.set_xy(pdf.l_margin, pdf.get_y())
            pdf.set_font("BodyBold", size=14)
            pdf.multi_cell(pdf.epw, 7, line[3:].strip(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
            i += 1
            continue
        if line.startswith("### "):
            pdf.ln(2)
            pdf.set_xy(pdf.l_margin, pdf.get_y())
            pdf.set_font("BodyBold", size=12)
            pdf.set_text_color(196, 92, 38)
            pdf.multi_cell(pdf.epw, 6.5, line[4:].strip(), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_text_color(30, 30, 30)
            i += 1
            continue
        if line.startswith("> "):
            quote = []
            while i < len(lines) and lines[i].startswith("> "):
                quote.append(lines[i][2:])
                i += 1
            pdf.set_left_margin(pdf.l_margin + 6)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("BodyItalic", size=10)
            pdf.set_text_color(50, 50, 50)
            inline(pdf, " ".join(quote), size=10)
            pdf.ln(7)
            pdf.set_left_margin(pdf.l_margin - 6)
            pdf.set_text_color(30, 30, 30)
            continue
        if re.match(r"^\d+\.\s", line) or line.startswith("- "):
            bullet = re.sub(r"^\d+\.\s", "", line)
            bullet = bullet[2:] if bullet.startswith("- ") else bullet
            pdf.set_x(pdf.l_margin + 4)
            pdf.set_font("Body", size=11)
            pdf.write(6, "•  ")
            inline(pdf, bullet, size=11)
            pdf.ln(7)
            i += 1
            continue
        if not line.strip():
            pdf.ln(2)
            i += 1
            continue
        pdf.set_x(pdf.l_margin)
        inline(pdf, line.strip(), size=11)
        pdf.ln(7)
        i += 1

    pdf.output(str(OUT))
    print("wrote", OUT, "pages", pdf.pages_count)


if __name__ == "__main__":
    main()
