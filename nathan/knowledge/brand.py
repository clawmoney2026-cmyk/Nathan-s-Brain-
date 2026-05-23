"""Brand tokens for customer-facing documents.

Single source of truth for the colors, typography, and rules that govern
anything a customer sees from Nathan — proposal PDFs, estimate PDFs, the
HTML body of cover emails, and any future cover sheet on a printed bid.

Why this lives in ``knowledge/`` instead of inline in ``pdf_gen.py``:
the PDF, the email, and any future deliverable should all pull from the
same palette and type scale, or two channels will drift apart and a
customer will notice (logo navy on the PDF, brighter blue in the email).

Heritage Navy is intentionally kept at ``#1f3a5f`` — that's the color on
every proposal already sent. Switching it would make new PDFs look like
they came from a different company than the old ones.

Palette decisions are seeded from the construction + home-services
guidance in `_external/ui-ux-pro-max-skill/src/ui-ux-pro-max/data/`
(`products.csv:51,55`, `colors.csv:51,55`, `ui-reasoning.csv:51,55`):
industrial grey + safety orange + trust blue, "Trust & Authority"
pattern, anti-pattern list (no AI purple/pink gradients on a
construction document).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from nathan.config import DATA_DIR


# ── Palette ─────────────────────────────────────────────────────────────────
# Hex strings (no leading '#') so they pass straight into reportlab's
# HexColor() and into HTML/CSS with a manual prefix where needed.


@dataclass(frozen=True, slots=True)
class Palette:
    # Brand
    primary: str = "#1f3a5f"        # Heritage Navy — already shipped on past PDFs
    accent: str = "#EA580C"         # Safety Orange — WCAG 3:1 vs white; for accent rules only

    # Neutrals (slate scale)
    ink: str = "#0F172A"            # Body text on white
    muted: str = "#475569"          # Subtitles, captions, secondary text
    border: str = "#E2E8F0"         # Table grids, hairline rules
    row_stripe: str = "#F1F5F9"     # Alternating table row
    surface: str = "#FFFFFF"        # Page background

    # Semantic
    danger: str = "#DC2626"         # Errors, strike-throughs, removed scope
    success: str = "#047857"        # Approved totals, "included" line items


PALETTE = Palette()


# ── Typography ──────────────────────────────────────────────────────────────
# ReportLab ships Helvetica by default — no font file needed. Sticking to
# the Helvetica family keeps proposals identical across machines (no
# missing-font fallbacks turning text into Courier).


@dataclass(frozen=True, slots=True)
class TypeScale:
    """Type scale in points (1pt = 1/72 inch). Email sizes are in px."""

    title_pt: float = 22.0          # Document title
    subtitle_pt: float = 11.0       # "Generated <date>" / customer name line
    h2_pt: float = 14.0             # Section heading
    body_pt: float = 10.5           # Body paragraphs
    table_pt: float = 10.0          # Table cells
    table_header_pt: float = 10.0   # Table header (bold)
    caption_pt: float = 9.5         # Footer, fine print

    # Email body equivalents (HTML pixels).
    body_email_px: float = 15.0
    h2_email_px: float = 18.0
    title_email_px: float = 24.0


TYPE = TypeScale()


# Fonts as ReportLab face names. Single family on purpose — mixing fonts is
# the #1 visual tell of a DIY-looking proposal.
FONT_FAMILY = "Helvetica"
FONT_BOLD = "Helvetica-Bold"


# ── Spacing ─────────────────────────────────────────────────────────────────
# 4-point rhythm. Use these instead of bare numbers in pdf_gen so spacing
# stays visually consistent across pages.

SPACE_XS = 4
SPACE_SM = 6
SPACE_MD = 8
SPACE_LG = 12
SPACE_XL = 18


# ── Anti-patterns: what NOT to ship on a customer-facing doc ────────────────
# Each entry is a specific failure mode we've seen (or that the upstream
# UI/UX research flagged) on construction-industry deliverables.

ANTI_PATTERNS: tuple[str, ...] = (
    # From upstream ui-reasoning.csv:51 (Construction/Architecture):
    "AI-generated purple/pink gradients anywhere on the doc",
    "2D-only flat layouts with no whitespace hierarchy",
    "Low-resolution images or pixelated logos",
    # From upstream ui-reasoning.csv:55 (Home Services):
    "Hidden contact info (phone/email not on page 1)",
    "Missing certifications/insurance line when relevant",
    # Construction-proposal specific (Nathan):
    "Emoji as structural icons (✅ ❌ in tables — render inconsistently on PDF readers)",
    "Mixed font families (Helvetica + Open Sans + Lato — looks DIY)",
    "Decimal-noise quantities (120.5847 yd³ — round to 0.5 or whole)",
    "Tiny print (<9pt) for terms/exclusions — reads as a hidden trap",
    "'Non-negotiable' / 'final' tone — Nathan's brand is direct but warm",
    "Consumer-tech effects (glassmorphism, neumorphism, animated GIFs in email)",
    "Lorem ipsum or unfilled placeholders escaping to the customer",
    "Sentence-case currency ('one thousand dollars') — always $1,000.00",
)


# ── Pre-delivery checklist ──────────────────────────────────────────────────
# Items that must be true before a PDF or email body goes to a customer.
# Used by the brand-look-and-feel skill as the final gate before send.

PRE_DELIVERY_CHECKLIST: tuple[str, ...] = (
    "Customer name, project, date, validity statement on page 1",
    "Total dollar figure visible without scrolling on page 1",
    "Every line item has quantity, unit, unit price, line total",
    "Currency formatted as $X,XXX.XX (commas, two decimals)",
    "Quantities rounded to 0.5 or whole — no decimal noise",
    "Assumptions block present — every assumption from the Estimator",
    "Validity period stated (default: 30 days from issue date)",
    "Nathan's contact info (phone + email) on page 1",
    "File name: <customer-slug>_<YYYYMMDD>.pdf — no spaces, lowercase",
    "Body text ≥ 10pt; no section smaller than 9pt",
    "Single font family (Helvetica) — no mixed faces",
    "No emoji, no placeholders, no Lorem ipsum",
    "Email subject: 'Proposal — <one-line job> — <Nathan's company>'",
    "Email body ≤ 4 sentences; PDF attached, not pasted inline",
)


# ── Logo ────────────────────────────────────────────────────────────────────
# Drop a PNG or JPG at ``data/brand/logo.png`` and it will appear at the top
# of every customer-facing PDF and as a header-bar accent in the cover email.
# No file → renders cleanly without one. Aspect ratio is preserved; the long
# dimension is capped at ~1.5in for PDFs (see ``pdf_gen.py``).

BRAND_DIR = DATA_DIR / "brand"
LOGO_CANDIDATES: tuple[str, ...] = ("logo.png", "logo.jpg", "logo.jpeg")


def logo_path() -> Path | None:
    """Return the first existing logo file under data/brand/, or None."""
    for name in LOGO_CANDIDATES:
        p = BRAND_DIR / name
        if p.exists():
            return p
    return None


# ── Reportlab integration helpers ───────────────────────────────────────────


def reportlab_styles():
    """Return a dict of ParagraphStyle objects keyed by role.

    Imported lazily so this module stays import-cheap for tools that only
    need the palette/checklist (e.g. the skill, the eval rubric).
    """
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

    base = getSampleStyleSheet()

    return {
        "title": ParagraphStyle(
            "BrandTitle",
            parent=base["Title"],
            fontName=FONT_BOLD,
            fontSize=TYPE.title_pt,
            textColor=colors.HexColor(PALETTE.primary),
            spaceAfter=SPACE_SM,
        ),
        "subtitle": ParagraphStyle(
            "BrandSubtitle",
            parent=base["Normal"],
            fontName=FONT_FAMILY,
            fontSize=TYPE.subtitle_pt,
            textColor=colors.HexColor(PALETTE.muted),
            spaceAfter=SPACE_XL,
        ),
        "heading": ParagraphStyle(
            "BrandHeading",
            parent=base["Heading2"],
            fontName=FONT_BOLD,
            fontSize=TYPE.h2_pt,
            textColor=colors.HexColor(PALETTE.primary),
            spaceBefore=SPACE_LG,
            spaceAfter=SPACE_MD,
        ),
        "body": ParagraphStyle(
            "BrandBody",
            parent=base["BodyText"],
            fontName=FONT_FAMILY,
            fontSize=TYPE.body_pt,
            textColor=colors.HexColor(PALETTE.ink),
            leading=TYPE.body_pt * 1.45,
        ),
        "caption": ParagraphStyle(
            "BrandCaption",
            parent=base["Normal"],
            fontName=FONT_FAMILY,
            fontSize=TYPE.caption_pt,
            textColor=colors.HexColor(PALETTE.muted),
        ),
    }


def reportlab_table_style():
    """TableStyle for line-item / estimate tables.

    Header row is Heritage Navy with white text. Body rows alternate
    white / slate-100 for scanability. Grid is hairline slate-200.
    """
    from reportlab.lib import colors
    from reportlab.platypus import TableStyle

    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(PALETTE.primary)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
            ("FONTNAME", (0, 1), (-1, -1), FONT_FAMILY),
            ("FONTSIZE", (0, 0), (-1, 0), TYPE.table_header_pt),
            ("FONTSIZE", (0, 1), (-1, -1), TYPE.table_pt),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("BOTTOMPADDING", (0, 0), (-1, 0), SPACE_MD),
            ("TOPPADDING", (0, 1), (-1, -1), SPACE_XS),
            ("BOTTOMPADDING", (0, 1), (-1, -1), SPACE_XS),
            (
                "ROWBACKGROUNDS",
                (0, 1),
                (-1, -1),
                [colors.HexColor(PALETTE.surface), colors.HexColor(PALETTE.row_stripe)],
            ),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor(PALETTE.border)),
        ]
    )
