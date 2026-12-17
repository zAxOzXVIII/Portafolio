"""Genera el CV en PDF a partir del documento Word fuente.

El diseño es automático: no depende de medidas fijas del .docx sino del rol de
cada párrafo (estilo de Word, numeración y líneas de fecha), de modo que al
editar el documento y volver a ejecutar el script el resultado se mantiene
ordenado y consistente.

Uso:
    python scripts/generate_cv_pdf.py
    python scripts/generate_cv_pdf.py --source "ruta\\cv.docx" --output "ruta\\cv.pdf"
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from fpdf import FPDF

ROOT = Path(__file__).resolve().parents[1]
DOCX_SOURCE = Path(r"d:\Documentos\Word\Marden B. curriculum.docx")
PDF_OUTPUT = ROOT / "assets" / "cv" / "Marden_Barrera_CV.pdf"
FONT_DIR = Path(r"C:\Windows\Fonts")

FAMILY = "Arial"
FONT_FILES = {
    "": FONT_DIR / "arial.ttf",
    "B": FONT_DIR / "arialbd.ttf",
    "I": FONT_DIR / "ariali.ttf",
    "BI": FONT_DIR / "arialbi.ttf",
}

# Página (mm)
MARGIN_X = 18.0
MARGIN_TOP = 15.0
MARGIN_BOTTOM = 15.0

# Tipografía (pt)
SIZE_NAME = 20.0
SIZE_CONTACT = 8.4
SIZE_SECTION = 10.2
SIZE_ENTRY = 9.8
SIZE_META = 8.0
SIZE_BODY = 8.9
SIZE_FOOTER = 7.2

# Interlineado (mm)
LINE_CONTACT = 4.4
LINE_SECTION = 5.4
LINE_ENTRY = 5.0
LINE_META = 4.2
LINE_BODY = 4.7

BULLET_INDENT = 4.6

# Paleta
INK = (26, 26, 29)
BODY = (58, 58, 62)
ROLE = (90, 100, 104)
MUTED = (126, 126, 132)
RULE = (214, 214, 220)
ACCENT = (196, 24, 80)

DATE_RE = re.compile(r"\b(?:19|20)\d{2}\b")
MONTH_RE = re.compile(
    r"^(?:ENERO|FEBRERO|MARZO|ABRIL|MAYO|JUNIO|JULIO|AGOSTO|"
    r"SEPTIEMBRE|OCTUBRE|NOVIEMBRE|DICIEMBRE)\b"
)
CONTACT_LINK_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|^[\d()+\s-]{7,}$")


@dataclass(frozen=True)
class Block:
    """Bloque de contenido ya clasificado para dibujar en el PDF."""

    kind: str  # section | entry | meta | bullet | text
    text: str


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def has_numbering(paragraph) -> bool:
    ppr = paragraph._element.find(qn("w:pPr"))
    return ppr is not None and ppr.find(qn("w:numPr")) is not None


def style_name(paragraph) -> str:
    return (paragraph.style.name or "").strip().lower()


def is_meta_line(text: str) -> bool:
    return text == text.upper() and bool(DATE_RE.search(text) or MONTH_RE.match(text))


def split_entry(text: str) -> tuple[str, str]:
    """Divide 'Institución — Rol' en (institución, rol)."""
    if " — " in text:
        head, role = text.split(" — ", 1)
        return head.rstrip(" ,;"), role.strip()
    return text, ""


def parse_document(doc) -> tuple[str, list[str], list[Block]]:
    """Extrae nombre, datos de contacto y bloques de contenido del .docx."""
    paragraphs = list(doc.paragraphs)
    texts = [clean(p.text) for p in paragraphs]

    title_idx = next(
        (i for i, p in enumerate(paragraphs) if style_name(p).startswith("title")), None
    )
    if title_idx is None:
        first = next((i for i, t in enumerate(texts) if t), None)
        if first is None:
            raise ValueError("El documento Word no tiene contenido")
        title_idx = first

    name = texts[title_idx]
    contact = [t for t in texts[:title_idx] if t]

    blocks: list[Block] = []
    prev_kind = "header"
    for index, paragraph in enumerate(paragraphs):
        text = texts[index]
        if not text or index <= title_idx:
            continue
        style = style_name(paragraph)
        if style.startswith("heading 1"):
            kind = "section"
        elif style.startswith("heading 2"):
            kind = "entry"
        elif has_numbering(paragraph) or style.startswith("list paragraph"):
            kind = "bullet"
        elif prev_kind == "entry" and is_meta_line(text):
            kind = "meta"
        else:
            kind = "text"
        blocks.append(Block(kind, text))
        prev_kind = kind

    return name, contact, blocks


class CVPdf(FPDF):
    """PDF con la tipografía y el espaciado del currículum."""

    def __init__(self) -> None:
        super().__init__(orientation="P", unit="mm", format="Letter")
        for style, font_file in FONT_FILES.items():
            if not font_file.exists():
                raise FileNotFoundError(f"Fuente no encontrada: {font_file}")
            self.add_font(FAMILY, style, str(font_file))
        self.set_auto_page_break(auto=True, margin=MARGIN_BOTTOM)
        self.set_margins(MARGIN_X, MARGIN_TOP, MARGIN_X)
        self.c_margin = 0.0  # sin relleno de celda: el texto queda al ras de las reglas
        self.set_creator("scripts/generate_cv_pdf.py")
        self.alias_nb_pages()

    @property
    def content_width(self) -> float:
        return self.w - self.l_margin - self.r_margin

    def footer(self) -> None:
        self.set_y(-MARGIN_BOTTOM + 2.0)
        self.set_font(FAMILY, "", SIZE_FOOTER)
        self.set_text_color(*MUTED)
        self.cell(0, 4.0, f"Página {self.page_no()} de {{nb}}", align="C")

    def gap(self, height: float) -> None:
        self.set_y(self.get_y() + height)

    def ensure_space(self, needed: float) -> None:
        """Salta de página si el siguiente bloque quedaría cortado."""
        if self.get_y() + needed > self.page_break_trigger:
            self.add_page()

    def render_header(self, name: str, contact: list[str]) -> None:
        size = SIZE_NAME
        self.set_font(FAMILY, "B", size)
        while size > 11 and self.get_string_width(name) > self.content_width:
            size -= 0.5
            self.set_font(FAMILY, "B", size)
        self.set_text_color(*INK)
        self.set_x(self.l_margin)
        self.cell(self.content_width, 9.6, name, new_x="LMARGIN", new_y="NEXT")

        if contact:
            self.set_font(FAMILY, "", SIZE_CONTACT)
            self.set_x(self.l_margin)
            for index, item in enumerate(contact):
                if index:
                    self.set_text_color(*MUTED)
                    self.write(LINE_CONTACT, "   ·   ")
                color = ACCENT if CONTACT_LINK_RE.search(item) else MUTED
                self.set_text_color(*color)
                self.write(LINE_CONTACT, item)
            self.gap(LINE_CONTACT + 1.4)
        else:
            self.gap(1.0)

        self.set_draw_color(*ACCENT)
        self.set_line_width(0.6)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.set_line_width(0.2)
        self.set_draw_color(*RULE)
        self.gap(1.4)

    def render_section(self, title: str) -> None:
        self.ensure_space(22.0)
        self.set_font(FAMILY, "B", SIZE_SECTION)
        self.set_text_color(*INK)
        self.set_x(self.l_margin)
        self.cell(self.content_width, LINE_SECTION, title.upper(), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*RULE)
        self.set_line_width(0.35)
        self.line(self.l_margin, self.get_y() - 0.5, self.w - self.r_margin, self.get_y() - 0.5)
        self.set_line_width(0.2)
        self.gap(2.8)

    def render_entry(self, text: str) -> None:
        head, role = split_entry(text)
        self.ensure_space(15.5)
        self.set_x(self.l_margin)
        self.set_font(FAMILY, "B", SIZE_ENTRY)
        self.set_text_color(*INK)
        self.write(LINE_ENTRY, head)
        if role:
            self.set_font(FAMILY, "I", SIZE_ENTRY)
            self.set_text_color(*ROLE)
            self.write(LINE_ENTRY, f" — {role}")
        self.gap(LINE_ENTRY + 0.3)

    def render_meta(self, text: str) -> None:
        self.set_font(FAMILY, "", SIZE_META)
        self.set_text_color(*MUTED)
        self.set_x(self.l_margin)
        self.multi_cell(self.content_width, LINE_META, text, align="L", new_x="LMARGIN", new_y="NEXT")
        self.gap(1.4)

    def render_bullet(self, text: str) -> None:
        self.ensure_space(LINE_BODY + 1.2)
        base_x = self.l_margin
        y = self.get_y()
        self.set_font(FAMILY, "B", SIZE_BODY)
        self.set_text_color(*ACCENT)
        self.set_xy(base_x + 0.3, y)
        self.cell(BULLET_INDENT - 0.3, LINE_BODY, "•")
        self.set_font(FAMILY, "", SIZE_BODY)
        self.set_text_color(*BODY)
        self.set_xy(base_x + BULLET_INDENT, y)
        self.set_left_margin(base_x + BULLET_INDENT)
        self.multi_cell(self.content_width, LINE_BODY, text, align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_left_margin(base_x)
        self.set_x(base_x)
        self.gap(0.9)

    def render_text(self, text: str) -> None:
        self.set_font(FAMILY, "", SIZE_BODY)
        self.set_text_color(*BODY)
        self.set_x(self.l_margin)
        self.multi_cell(self.content_width, LINE_BODY, text, align="L", new_x="LMARGIN", new_y="NEXT")
        self.gap(1.0)

    def render_blocks(self, blocks: list[Block]) -> None:
        prev = "header"
        for block in blocks:
            if block.kind == "section":
                if prev != "header":
                    self.gap(1.8)
                self.render_section(block.text)
            elif block.kind == "entry":
                if prev in {"text", "bullet", "meta"}:
                    self.gap(1.8)
                self.render_entry(block.text)
            elif block.kind == "meta":
                self.render_meta(block.text)
            elif block.kind == "bullet":
                self.render_bullet(block.text)
            else:
                self.render_text(block.text)
            prev = block.kind


def build_pdf(source: Path, output: Path) -> tuple[Path, int, int]:
    if not source.exists():
        raise FileNotFoundError(f"No se encontró el documento Word fuente: {source}")
    document = Document(str(source))
    name, contact, blocks = parse_document(document)

    pdf = CVPdf()
    pdf.set_title(f"{name} — Currículum")
    pdf.set_author(name)
    pdf.set_subject("Currículum vitae")
    pdf.add_page()
    pdf.render_header(name, contact)
    pdf.render_blocks(blocks)

    output.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(output))
    return output, pdf.page_no(), len(blocks)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Genera el CV en PDF desde el documento Word fuente.")
    parser.add_argument("--source", type=Path, default=DOCX_SOURCE, help="Documento Word (.docx) de entrada.")
    parser.add_argument("--output", type=Path, default=PDF_OUTPUT, help="Ruta del PDF de salida.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output, pages, blocks = build_pdf(args.source, args.output)
    print(f"PDF generado: {output}")
    print(f"Páginas: {pages} | Bloques: {blocks}")


if __name__ == "__main__":
    main()