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
"""Gets the plain text out of the file formats AI Kit can read without extra packages."""
import io
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

from odoo.tools.pdf import PdfFileReader

MAX_UNZIPPED_BYTES = 40 * 1024 * 1024
MAX_PDF_PAGES = 300
WORD_NAMESPACE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT_MIMES = ("application/json", "application/xml", "application/x-yaml", "application/csv")
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
BLOCK_TAGS = frozenset({"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"})
SKIPPED_TAGS = frozenset({"script", "style", "noscript", "template", "svg", "head"})


class UnsupportedFile(ValueError):
    """The file format cannot be turned into text here."""


class _TextCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIPPED_TAGS:
            self._skipping += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self._skipping = max(0, self._skipping - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skipping:
            self.parts.append(data)


def html_to_text(markup):
    collector = _TextCollector()
    collector.feed(markup or "")
    collector.close()
    return "".join(collector.parts)


def _decode(data):
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _pdf_text(data):
    try:
        reader = PdfFileReader(io.BytesIO(data), strict=False)
        pages = []
        for index, page in enumerate(reader.pages):
            if index >= MAX_PDF_PAGES:
                break
            pages.append(page.extract_text() or "")
    except Exception as error:  # noqa: BLE001 - the PDF library raises many unrelated types on damaged files
        raise UnsupportedFile(f"the PDF could not be read ({type(error).__name__})") from error
    return "\n\n".join(pages)


def _docx_text(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > MAX_UNZIPPED_BYTES:
                raise UnsupportedFile("the document is too large")
            # The archive holds plain OOXML written by a word processor: no entities to expand.
            root = ElementTree.fromstring(archive.read(info))  # noqa: S314
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise UnsupportedFile("the document could not be read") from error
    paragraphs = []
    for paragraph in root.iter(f"{WORD_NAMESPACE}p"):
        parts = []
        for node in paragraph.iter():
            if node.tag == f"{WORD_NAMESPACE}t":
                parts.append(node.text or "")
            elif node.tag in (f"{WORD_NAMESPACE}tab", f"{WORD_NAMESPACE}br"):
                parts.append(" ")
        paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def is_text_file(mime, name=""):
    mime = (mime or "").split(";")[0].strip().lower()
    return (
        mime.startswith("text/") or mime in TEXT_MIMES or mime in ("application/pdf", DOCX_MIME)
        or (name or "").lower().endswith((".md", ".txt", ".csv", ".docx", ".pdf", ".html", ".htm"))
    )


def extract_text(data, mime, name=""):
    """Return the text of a file.

    :raises UnsupportedFile: for formats that need a model to be read (pictures,
        audio, scans) or that are not supported
    """
    mime = (mime or "").split(";")[0].strip().lower()
    name = (name or "").lower()
    if mime == "application/pdf" or name.endswith(".pdf"):
        return _pdf_text(data)
    if mime == DOCX_MIME or name.endswith(".docx"):
        return _docx_text(data)
    if mime in ("text/html", "application/xhtml+xml") or name.endswith((".html", ".htm")):
        return html_to_text(_decode(data))
    if mime.startswith("text/") or mime in TEXT_MIMES or name.endswith((".md", ".txt", ".csv")):
        return _decode(data)
    raise UnsupportedFile(f"files of type {mime or 'unknown'} cannot be read as text")
