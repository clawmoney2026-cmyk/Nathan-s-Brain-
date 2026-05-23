"""PDF generation — proposals, estimates, summaries.

Built on ReportLab. The agent passes a structured outline; we render a
clean, professional-looking PDF into ``data/documents/``.

Visual styling (palette, type scale, table look) comes from
[nathan/knowledge/brand.py](../knowledge/brand.py) — the single source of
truth for any customer-facing document. Don't hardcode colors or font
sizes here; the email body and any future deliverable need to match.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from nathan.agents.base import Tool
from nathan.config import DOCUMENTS_DIR, ensure_dirs
from nathan.knowledge import brand


def generate_pdf_document(
    title: str,
    sections: list[dict],
    filename: str | None = None,
    subtitle: str | None = None,
) -> dict:
    """Render a structured document to PDF.

    ``sections`` is a list of dicts; each dict is one of:
        {"type": "heading", "text": "Section title"}
        {"type": "paragraph", "text": "Body text..."}
        {"type": "bullets", "items": ["First", "Second", "Third"]}
        {"type": "table", "headers": [...], "rows": [[...], [...]]}
    """
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        Image,
        ListFlowable,
        ListItem,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
    )
    from reportlab.lib.utils import ImageReader

    ensure_dirs()
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in title).strip()
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{safe_title or 'document'}_{ts}.pdf"
    out_path = (DOCUMENTS_DIR / filename).resolve()

    styles = brand.reportlab_styles()
    table_style = brand.reportlab_table_style()

    story: list = []

    # Optional logo: data/brand/logo.png|jpg. Long edge capped at 1.5in so the
    # logo never dominates the page. Aspect ratio preserved.
    logo = brand.logo_path()
    if logo is not None:
        reader = ImageReader(str(logo))
        src_w, src_h = reader.getSize()
        max_long_edge = 1.5 * inch
        scale = min(max_long_edge / src_w, max_long_edge / src_h, 1.0)
        story.append(Image(str(logo), width=src_w * scale, height=src_h * scale))
        story.append(Spacer(1, brand.SPACE_MD))

    story.append(Paragraph(title, styles["title"]))
    if subtitle:
        story.append(Paragraph(subtitle, styles["subtitle"]))
    else:
        story.append(
            Paragraph(
                f"Generated {datetime.now().strftime('%B %d, %Y')}",
                styles["subtitle"],
            )
        )

    for section in sections:
        kind = section.get("type", "paragraph")

        if kind == "heading":
            story.append(Paragraph(section.get("text", ""), styles["heading"]))

        elif kind == "paragraph":
            story.append(Paragraph(section.get("text", ""), styles["body"]))
            story.append(Spacer(1, brand.SPACE_SM))

        elif kind == "bullets":
            items = section.get("items", [])
            flow = ListFlowable(
                [ListItem(Paragraph(str(i), styles["body"])) for i in items],
                bulletType="bullet",
            )
            story.append(flow)
            story.append(Spacer(1, brand.SPACE_SM))

        elif kind == "table":
            headers = section.get("headers", [])
            rows = section.get("rows", [])
            data = [headers, *rows] if headers else rows
            if data:
                tbl = Table(data, hAlign="LEFT")
                tbl.setStyle(table_style)
                story.append(tbl)
                story.append(Spacer(1, brand.SPACE_MD))

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        title=title,
    )
    doc.build(story)

    return {
        "file_path": str(out_path),
        "title": title,
        "sections": len(sections),
        "size_bytes": Path(out_path).stat().st_size,
    }


PDF_TOOL = Tool(
    name="generate_pdf_document",
    description=(
        "Render a structured document (proposal, estimate, summary, report) "
        "to a polished PDF saved in data/documents/. Sections is a list where "
        "each entry has 'type' set to 'heading', 'paragraph', 'bullets', or "
        "'table'. Use this whenever Nathan asks for an estimate PDF, a "
        "proposal, or a written summary he can send to a customer."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Document title."},
            "subtitle": {
                "type": "string",
                "description": "Optional subtitle / customer name / project name.",
            },
            "sections": {
                "type": "array",
                "description": "Ordered list of content sections.",
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {
                            "type": "string",
                            "enum": ["heading", "paragraph", "bullets", "table"],
                        },
                        "text": {"type": "string"},
                        "items": {"type": "array", "items": {"type": "string"}},
                        "headers": {"type": "array", "items": {"type": "string"}},
                        "rows": {
                            "type": "array",
                            "items": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                    "required": ["type"],
                },
            },
            "filename": {
                "type": "string",
                "description": "Optional. Defaults to <title>_<timestamp>.pdf.",
            },
        },
        "required": ["title", "sections"],
    },
    func=generate_pdf_document,
)
