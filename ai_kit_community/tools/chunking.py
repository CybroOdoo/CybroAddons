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
"""Cuts a text into passages small enough to index and to quote."""
import re

DEFAULT_SIZE = 1200
DEFAULT_OVERLAP = 150
PARAGRAPH_RE = re.compile(r"\n\s*\n")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
SPACES_RE = re.compile(r"[ \t\r\f\v]+")


def clean_text(text):
    """Collapse runs of spaces and blank lines, and drop characters PostgreSQL refuses."""
    text = SPACES_RE.sub(" ", (text or "").replace("\x00", ""))
    lines = [line.strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _pieces(text, size):
    """Yield parts of ``text`` no longer than ``size``, cut at the most natural place available."""
    for paragraph in PARAGRAPH_RE.split(text):
        paragraph = paragraph.strip()
        if len(paragraph) <= size:
            if paragraph:
                yield paragraph
            continue
        for sentence in SENTENCE_RE.split(paragraph):
            while len(sentence) > size:
                cut = sentence.rfind(" ", 0, size)
                cut = cut if cut > size // 2 else size
                yield sentence[:cut].strip()
                sentence = sentence[cut:].strip()
            if sentence:
                yield sentence


def split_text(text, size=DEFAULT_SIZE, overlap=DEFAULT_OVERLAP):
    """Return the passages of ``text``; each starts with the end of the one before.

    The overlap keeps a sentence that straddles two passages findable in both.
    """
    text = clean_text(text)
    if not text:
        return []
    chunks = []
    current = ""
    for piece in _pieces(text, size):
        if current and len(current) + len(piece) + 1 > size:
            chunks.append(current)
            tail = current[-overlap:] if overlap else ""
            # Start the overlap on a word, not in the middle of one.
            tail = tail[tail.find(" ") + 1:] if " " in tail else ""
            current = f"{tail}\n{piece}" if tail and len(tail) + len(piece) + 1 <= size else piece
        else:
            current = f"{current}\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks
