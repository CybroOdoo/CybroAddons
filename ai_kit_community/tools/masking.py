# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Reversible masking of personal data.

Before a conversation leaves for a provider, e-mail addresses, phone numbers,
bank accounts, card numbers and custom identifiers are replaced by stable
placeholders such as ``[EMAIL_1]``. The answer is translated back, so the user
reads real values while the provider never receives them.
"""
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
CARD_RE = re.compile(r"(?<![\w-])\d(?:[ -]?\d){12,18}(?![\w-])")
PHONE_RE = re.compile(r"(?<![\w.,/-])\+?\(?\d[\d\s().-]{6,}\d(?![\w-])")
ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
PLACEHOLDER_RE = re.compile(r"\[[A-Z]+_\d+\]")
# What the beginning of a placeholder looks like while it is still arriving.
PARTIAL_PLACEHOLDER_RE = re.compile(r"\[[A-Z]*(?:_\d*)?$")
MAX_PLACEHOLDER_LENGTH = 24


def _digits(text):
    return [int(char) for char in text if char.isdigit()]


def _is_card(text):
    """Luhn check: keeps order numbers and other long digit runs out."""
    digits = _digits(text)
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _is_phone(text):
    count = len(_digits(text))
    if ISO_DATE_RE.match(text):
        return False
    if text.isdigit():
        # A bare run of digits is more often an order or serial number once it gets long.
        return 9 <= count <= 12
    return 9 <= count <= 15


class Masker:
    """Replaces personal data by placeholders and back.

    :param dict mapping: ``{placeholder: original}`` from earlier turns, so a value
        keeps the same placeholder for a whole conversation
    :param extra_patterns: regular expressions of identifiers specific to the organisation
    """

    def __init__(self, mapping=None, extra_patterns=()):
        self.mapping = dict(mapping or {})
        self._placeholders = {original: placeholder for placeholder, original in self.mapping.items()}
        self._rules = [
            ("EMAIL", EMAIL_RE, None),
            ("IBAN", IBAN_RE, None),
            ("CARD", CARD_RE, _is_card),
            ("PHONE", PHONE_RE, _is_phone),
        ]
        for pattern in extra_patterns:
            try:
                self._rules.append(("ID", re.compile(pattern), None))
            except re.error:
                # A pattern the administrator mistyped must not block every request.
                continue

    def _placeholder(self, label, original):
        placeholder = self._placeholders.get(original)
        if not placeholder:
            count = sum(1 for known in self.mapping if known.startswith(f"[{label}_")) + 1
            placeholder = f"[{label}_{count}]"
            self.mapping[placeholder] = original
            self._placeholders[original] = placeholder
        return placeholder

    def mask(self, text):
        if not text or not isinstance(text, str):
            return text
        for label, pattern, accept in self._rules:
            def replace(match, label=label, accept=accept):
                original = match.group(0)
                if PLACEHOLDER_RE.fullmatch(original) or (accept and not accept(original)):
                    return original
                return self._placeholder(label, original)
            text = pattern.sub(replace, text)
        return text

    def unmask(self, text):
        if not text or not isinstance(text, str) or not self.mapping:
            return text
        return PLACEHOLDER_RE.sub(lambda match: self.mapping.get(match.group(0), match.group(0)), text)

    def _walk(self, value, convert):
        if isinstance(value, str):
            return convert(value)
        if isinstance(value, list):
            return [self._walk(item, convert) for item in value]
        if isinstance(value, dict):
            return {key: self._walk(item, convert) for key, item in value.items()}
        return value

    def mask_data(self, value):
        return self._walk(value, self.mask)

    def unmask_data(self, value):
        return self._walk(value, self.unmask)

    def mask_messages(self, messages):
        """Return a masked copy of a neutral conversation."""
        masked = []
        for message in messages:
            row = dict(message, content=self.mask(message["content"]))
            if message.get("tool_calls"):
                row["tool_calls"] = [
                    dict(call, arguments=self.mask_data(call["arguments"])) for call in message["tool_calls"]
                ]
            masked.append(row)
        return masked


class StreamUnmasker:
    """Translates placeholders back in a text that arrives in pieces.

    A placeholder may be cut in two by the provider, so the end of each piece
    is held back while it could still be the start of one.
    """

    def __init__(self, masker):
        self.masker = masker
        self._held = ""

    def feed(self, text):
        text = self._held + text
        self._held = ""
        cut = text.rfind("[")
        if cut >= 0 and len(text) - cut < MAX_PLACEHOLDER_LENGTH and PARTIAL_PLACEHOLDER_RE.fullmatch(text[cut:]):
            self._held = text[cut:]
            text = text[:cut]
        return self.masker.unmask(text)

    def flush(self):
        text, self._held = self._held, ""
        return self.masker.unmask(text)
