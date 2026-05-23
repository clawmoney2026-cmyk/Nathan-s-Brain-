# Brand — Master Source of Truth

Single canonical reference for anything a customer sees from Nathan: proposal PDFs, estimate PDFs, the body of cover emails, printed bid sheets.

**Why this file exists, not just code:** the palette and rules need to be readable by Nathan and by Claude without running Python. The numbers in [nathan/knowledge/brand.py](../../nathan/knowledge/brand.py) are the binding values for code; this file is the human-readable mirror plus the *why*.

> If you change a token here, also change it in `brand.py` and re-run a sample proposal to verify. The Python module wins on conflict.

---

## Palette

| Role | Hex | Use |
|------|-----|-----|
| Heritage Navy | `#1f3a5f` | Title, section headings, table header background |
| Safety Orange | `#EA580C` | **Accent only** — call-out boxes, key total emphasis. Never body text. WCAG 3:1 on white (large text only). |
| Ink | `#0F172A` | Body text |
| Muted | `#475569` | Subtitles, captions, secondary line items |
| Border | `#E2E8F0` | Table grid, hairline rules |
| Row Stripe | `#F1F5F9` | Alternating table rows |
| Surface | `#FFFFFF` | Page background |
| Danger | `#DC2626` | Strike-through, removed scope |
| Success | `#047857` | Approved totals, "included" indicators |

**Why Heritage Navy at `#1f3a5f` and not the upstream Trust Blue `#1E40AF`:** every proposal already shipped uses `#1f3a5f`. A brighter blue on new PDFs would make new docs look like a different company than the old ones. Consistency beats theoretical optimization.

---

## Typography

**Family: Helvetica.** Single family on purpose — mixing Helvetica + Open Sans + Lato is the #1 visual tell of a DIY-looking proposal. ReportLab ships Helvetica by default so PDFs render identically on any machine.

| Role | Size | Weight | Color |
|------|------|--------|-------|
| Title | 22pt | Bold | Heritage Navy |
| Subtitle | 11pt | Regular | Muted |
| Section H2 | 14pt | Bold | Heritage Navy |
| Body | 10.5pt | Regular | Ink |
| Table cell | 10pt | Regular | Ink |
| Table header | 10pt | Bold | White on Navy |
| Caption / fine print | 9.5pt | Regular | Muted |

**No section may be smaller than 9pt.** Tiny print reads as a hidden trap to customers.

Email body equivalents (HTML): body 15px, H2 18px, title 24px.

---

## Spacing

4-point rhythm. Use `SPACE_XS=4, SM=6, MD=8, LG=12, XL=18` from `brand.py`. Don't sprinkle bare numbers.

---

## Anti-patterns

These come from the upstream UI/UX research for Construction/Architecture and Home Services product types, plus Nathan-specific rules. **Each one is a failure that would make a customer take the bid less seriously.**

- AI-generated purple/pink gradients anywhere on the doc
- 2D-only flat layouts with no whitespace hierarchy
- Low-resolution images or pixelated logos
- Hidden contact info (phone/email not on page 1)
- Missing certifications/insurance line when relevant
- Emoji as structural icons (`✅ ❌` in tables — render inconsistently on PDF readers)
- Mixed font families (Helvetica + Open Sans + Lato — looks DIY)
- Decimal-noise quantities (`120.5847 yd³` — round to 0.5 or whole)
- Tiny print (<9pt) for terms/exclusions — reads as a hidden trap
- "Non-negotiable" / "final" tone — Nathan's brand is direct but warm
- Consumer-tech effects (glassmorphism, neumorphism, animated GIFs in email)
- Lorem ipsum or unfilled placeholders escaping to the customer
- Sentence-case currency ("one thousand dollars") — always `$1,000.00`

---

## Pre-delivery checklist

Run before every customer-facing send (PDF or email):

- [ ] Customer name, project, date, validity statement on page 1
- [ ] Total dollar figure visible without scrolling on page 1
- [ ] Every line item has quantity, unit, unit price, line total
- [ ] Currency formatted as `$X,XXX.XX` (commas, two decimals)
- [ ] Quantities rounded to 0.5 or whole — no decimal noise
- [ ] Assumptions block present — every assumption from the Estimator
- [ ] Validity period stated (default: 30 days from issue date)
- [ ] Nathan's contact info (phone + email) on page 1
- [ ] File name: `<customer-slug>_<YYYYMMDD>.pdf` — no spaces, lowercase
- [ ] Body text ≥ 10pt; no section smaller than 9pt
- [ ] Single font family (Helvetica) — no mixed faces
- [ ] No emoji, no placeholders, no Lorem ipsum
- [ ] Email subject: `Proposal — <one-line job> — <Nathan's company>`
- [ ] Email body ≤ 4 sentences; PDF attached, not pasted inline

---

## Per-customer overrides

Customer-specific deviations live in `data/brand/customers/<customer-slug>.md`. The `brand-look-and-feel` skill reads the customer override (if present) before falling back to this MASTER file.

A typical override is one paragraph:

```markdown
# Henderson — brand override
Wants everything in metric. Address Bill Henderson (not "the Hendersons").
Phone redacted from cover page — he asked for email-only on first contact.
```

If no override exists, MASTER wins.
