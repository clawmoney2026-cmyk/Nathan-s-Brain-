"""PowerPoint generation — proposals, project pitches, training decks.

Built on python-pptx. The agent passes a slide outline; we render a clean
16:9 deck into ``data/documents/``.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from nathan.agents.base import Tool
from nathan.config import DOCUMENTS_DIR, ensure_dirs


def generate_pptx_presentation(
    title: str,
    slides: list[dict],
    filename: str | None = None,
    subtitle: str | None = None,
) -> dict:
    """Render a slide deck.

    ``slides`` is a list of dicts. Each is one of:
        {"type": "title", "title": "...", "subtitle": "..."}
        {"type": "bullets", "title": "...", "bullets": ["...", "..."]}
        {"type": "two_column", "title": "...", "left": [...], "right": [...]}
        {"type": "section_header", "title": "..."}
    """
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE

    ensure_dirs()
    safe_title = "".join(c if c.isalnum() or c in " -_" else "_" for c in title).strip()
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{safe_title or 'presentation'}_{ts}.pptx"
    out_path = (DOCUMENTS_DIR / filename).resolve()

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    def _add_title_slide(_title: str, _subtitle: str | None) -> None:
        layout = prs.slide_layouts[0]
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = _title
        if slide.placeholders and len(slide.placeholders) > 1:
            slide.placeholders[1].text = _subtitle or datetime.now().strftime("%B %d, %Y")

    def _add_bullets_slide(_title: str, bullets: list[str]) -> None:
        layout = prs.slide_layouts[1]  # title + content
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = _title
        body = slide.placeholders[1].text_frame
        body.clear()
        for i, b in enumerate(bullets):
            if i == 0:
                body.text = str(b)
            else:
                p = body.add_paragraph()
                p.text = str(b)
                p.level = 0

    def _add_section_header(_title: str) -> None:
        layout = prs.slide_layouts[2] if len(prs.slide_layouts) > 2 else prs.slide_layouts[0]
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = _title

    def _add_two_column_slide(_title: str, left: list[str], right: list[str]) -> None:
        layout = prs.slide_layouts[5]  # title only
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = _title

        # Add two text boxes manually for the columns.
        col_w = Inches(5.8)
        col_h = Inches(5.0)
        top = Inches(1.7)
        for items, x in ((left, Inches(0.5)), (right, Inches(7.0))):
            box = slide.shapes.add_textbox(x, top, col_w, col_h)
            tf = box.text_frame
            tf.word_wrap = True
            for i, item in enumerate(items):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = f"• {item}"
                p.font.size = Pt(18)

    # First slide is always a title slide.
    _add_title_slide(title, subtitle)

    for slide in slides:
        kind = slide.get("type", "bullets")
        if kind == "title":
            _add_title_slide(slide.get("title", ""), slide.get("subtitle"))
        elif kind == "section_header":
            _add_section_header(slide.get("title", ""))
        elif kind == "two_column":
            _add_two_column_slide(
                slide.get("title", ""),
                slide.get("left", []),
                slide.get("right", []),
            )
        else:  # bullets (default)
            _add_bullets_slide(slide.get("title", ""), slide.get("bullets", []))

    prs.save(str(out_path))
    return {
        "file_path": str(out_path),
        "title": title,
        "slide_count": len(prs.slides),
        "size_bytes": Path(out_path).stat().st_size,
    }


PPTX_TOOL = Tool(
    name="generate_pptx_presentation",
    description=(
        "Render a slide deck (.pptx) saved in data/documents/. Each slide entry "
        "has 'type' set to 'title', 'bullets', 'two_column', or 'section_header'. "
        "Use this when Nathan wants to pitch a project, train a crew, or present "
        "a proposal."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "subtitle": {"type": "string"},
            "slides": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "type": {
                            "type": "string",
                            "enum": ["title", "bullets", "two_column", "section_header"],
                        },
                        "title": {"type": "string"},
                        "subtitle": {"type": "string"},
                        "bullets": {"type": "array", "items": {"type": "string"}},
                        "left": {"type": "array", "items": {"type": "string"}},
                        "right": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["type"],
                },
            },
            "filename": {"type": "string"},
        },
        "required": ["title", "slides"],
    },
    func=generate_pptx_presentation,
)
