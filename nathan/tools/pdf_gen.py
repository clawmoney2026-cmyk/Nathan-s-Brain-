"""PDF generation — proposals, estimates, summaries.

Built on ReportLab. The agent passes a structured outline; we render a
clean, professional-looking PDF into ``data/documents/``.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from nathan.agents.base import Tool
from nathan.config import DOCUMENTS_DIR, ensure_dirs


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
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
        ListFlowable,
        ListItem,
    )

    ensure_dirs()
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in title).strip()
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{safe_title or 'document'}_{ts}.pdf"
    out_path = (DOCUMENTS_DIR / filename).resolve()

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleStyle",
        parent=styles["Title"],
        fontSize=22,
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "SubtitleStyle",
        parent=styles["Normal"],
        fontSize=11,
        textColor=colors.HexColor("#555555"),
        spaceAfter=18,
    )
    heading_style = ParagraphStyle(
        "Heading",
        parent=styles["Heading2"],
        fontSize=14,
        textColor=colors.HexColor("#1f3a5f"),
        spaceBefore=12,
        spaceAfter=8,
    )

    story: list = [Paragraph(title, title_style)]
    if subtitle:
        story.append(Paragraph(subtitle, subtitle_style))
    else:
        story.append(
            Paragraph(
                f"Generated {datetime.now().strftime('%B %d, %Y')}",
                subtitle_style,
            )
        )

    for section in sections:
        kind = section.get("type", "paragraph")

        if kind == "heading":
            story.append(Paragraph(section.get("text", ""), heading_style))

        elif kind == "paragraph":
            story.append(Paragraph(section.get("text", ""), styles["BodyText"]))
            story.append(Spacer(1, 6))

        elif kind == "bullets":
            items = section.get("items", [])
            flow = ListFlowable(
                [ListItem(Paragraph(str(i), styles["BodyText"])) for i in items],
                bulletType="bullet",
            )
            story.append(flow)
            story.append(Spacer(1, 6))

        elif kind == "table":
            headers = section.get("headers", [])
            rows = section.get("rows", [])
            data = [headers, *rows] if headers else rows
            if data:
                tbl = Table(data, hAlign="LEFT")
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                            ("FONTSIZE", (0, 0), (-1, -1), 10),
                            ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f4f7")]),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
                        ]
                    )
                )
                story.append(tbl)
                story.append(Spacer(1, 8))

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
