# -*- coding: utf-8 -*-
"""Phone number helpers. WhatsApp identifies people by their full
international number as digits only (no '+', no spaces), e.g. 919876543210."""


def digits_only(raw):
    return "".join(c for c in (raw or "") if c.isdigit())


def normalize_number(raw, country=None):
    """Return the WhatsApp-format number for ``raw``.

    - "+91 98765 43210" / "0091 98765..." -> "919876543210"
    - a local number ("098765 43210", "9876543210") gets ``country``'s calling
      code prepended (leading trunk zeros dropped)
    - anything else is returned as digits, assumed to be international already
    """
    raw = (raw or "").strip()
    number = digits_only(raw)
    if not number:
        return ""
    if raw.startswith("+"):
        return number
    if number.startswith("00"):
        return number[2:]
    code = str(country.phone_code) if country and country.phone_code else ""
    if code:
        if number.startswith("0"):
            return code + number.lstrip("0")
        if len(number) <= 10:
            return code + number
    return number


def partner_number(partner, company=None):
    """Normalized WhatsApp number of a res.partner."""
    country = partner.country_id or (company or partner.env.company).country_id
    return normalize_number(partner.phone, country)
