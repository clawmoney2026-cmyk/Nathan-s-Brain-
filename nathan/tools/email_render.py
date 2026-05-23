"""Cover-email HTML rendering for customer-facing proposals.

The cover email needs to feel like the same business that produced the
PDF — same palette, same tone, same total format. This module is the
single rendering path the ``generate-proposal`` workflow uses when staging
a Gmail HTML draft, so the PDF and the email can never visually drift.

Design choices specific to email (vs PDF):

* All styles are **inline**. Gmail/Outlook strip ``<style>`` blocks. Every
  CSS rule lives on its element.
* The logo is **not embedded**. Embedded images get blocked by many clients
  until "show images" is clicked, which would hide the only branding signal.
  We use color + typography for brand presence; the PDF attachment carries
  the logo.
* Font stack mimics Helvetica with system fallbacks. Loading a webfont in
  email is a deliverability liability and not all clients honor it anyway.
* Max width 600px — the de-facto safe width for email rendering.
* One accent rule only (the headline total). Multiple accents in an email
  body read as marketing spam, not a personal proposal.

Tokens come from :mod:`nathan.knowledge.brand`; never hardcode colors or
sizes here.
"""

from __future__ import annotations

from html import escape

from nathan.knowledge import brand


# System-font stack that approximates Helvetica everywhere a customer might
# open the email. Falls through to sans-serif on truly old clients.
EMAIL_FONT_STACK = (
    '"Helvetica Neue", Helvetica, Arial, "Liberation Sans", sans-serif'
)


def render_proposal_email_html(
    customer_name: str,
    job_one_liner: str,
    body_paragraphs: list[str],
    *,
    headline_total: str | None = None,
    validity_days: int = 30,
    signoff: str = "Nathan",
    company_name: str | None = None,
) -> str:
    """Return the HTML body for a proposal cover email.

    Parameters
    ----------
    customer_name
        First name preferred ("Bill", not "Mr. Henderson"). Used in the
        greeting line.
    job_one_liner
        Short job description ("driveway replacement at 14 Oak Lane").
        Used inline in the first sentence.
    body_paragraphs
        2–3 short paragraphs. Each becomes its own ``<p>``. Don't include
        the greeting or sign-off — those are added.
    headline_total
        Optional bold accent total like ``"$14,829.00"``. If passed, gets
        an inline accent block above the body. Format the string yourself
        (commas + two decimals); this function does no math.
    validity_days
        Default 30. Stated in a small caption line above the sign-off.
    signoff
        Defaults to "Nathan". Override if Nathan signs differently for a
        specific customer.
    company_name
        Optional. If provided, appended as the second line of the sign-off
        in muted color.

    Returns
    -------
    str
        Inline-styled HTML, safe to drop straight into a Gmail draft body.
        ASCII-quote-safe and HTML-escaped — caller does not need to escape
        the inputs.
    """
    p = brand.PALETTE
    type_ = brand.TYPE

    base_style = (
        f"font-family:{EMAIL_FONT_STACK};"
        f"color:{p.ink};"
        f"font-size:{type_.body_email_px}px;"
        f"line-height:1.55;"
    )

    container_style = (
        "max-width:600px;"
        "margin:0 auto;"
        "padding:24px;"
        f"background:{p.surface};"
    )

    headline_style = (
        f"font-family:{EMAIL_FONT_STACK};"
        f"color:{p.primary};"
        f"font-size:{type_.h2_email_px}px;"
        "font-weight:700;"
        "margin:0 0 4px 0;"
    )

    total_block_style = (
        f"border-left:4px solid {p.accent};"
        f"padding:8px 12px;"
        f"margin:16px 0;"
        f"background:{p.row_stripe};"
        f"font-size:{type_.h2_email_px}px;"
        f"font-weight:700;"
        f"color:{p.primary};"
    )

    caption_style = (
        f"font-family:{EMAIL_FONT_STACK};"
        f"color:{p.muted};"
        f"font-size:13px;"
        f"margin:24px 0 4px 0;"
    )

    signoff_primary_style = (
        f"font-family:{EMAIL_FONT_STACK};"
        f"color:{p.ink};"
        f"font-size:{type_.body_email_px}px;"
        "margin:0;"
    )

    signoff_company_style = (
        f"font-family:{EMAIL_FONT_STACK};"
        f"color:{p.muted};"
        "font-size:13px;"
        "margin:0;"
    )

    parts: list[str] = []
    parts.append(f'<div style="{base_style}">')
    parts.append(f'<div style="{container_style}">')
    parts.append(
        f'<p style="{headline_style}">Proposal — {escape(job_one_liner)}</p>'
    )
    parts.append(
        f'<p style="margin:0 0 16px 0;color:{p.muted};font-size:13px;">'
        f"For {escape(customer_name)}"
        "</p>"
    )

    parts.append(f'<p style="margin:0 0 12px 0;">Hi {escape(customer_name)},</p>')

    for para in body_paragraphs:
        parts.append(f'<p style="margin:0 0 12px 0;">{escape(para)}</p>')

    if headline_total:
        parts.append(
            f'<div style="{total_block_style}">'
            f"Total: {escape(headline_total)}"
            "</div>"
        )

    parts.append(
        f'<p style="{caption_style}">Pricing valid for {validity_days} days from issue.</p>'
    )

    parts.append(f'<p style="{signoff_primary_style}">— {escape(signoff)}</p>')
    if company_name:
        parts.append(
            f'<p style="{signoff_company_style}">{escape(company_name)}</p>'
        )

    parts.append("</div>")  # container
    parts.append("</div>")  # base
    return "".join(parts)


__all__ = ["render_proposal_email_html", "EMAIL_FONT_STACK"]
