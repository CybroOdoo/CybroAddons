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
"""Minimal Server-Sent Events reader."""


def iter_sse(lines):
    """Yield ``(event_name, data)`` for every event in an SSE line stream.

    :param lines: iterable of decoded text lines without their line ending
    """
    event_name = ""
    data_parts = []
    for line in lines:
        if line is None:
            continue
        if line == "":
            if data_parts:
                yield event_name, "\n".join(data_parts)
            event_name = ""
            data_parts = []
            continue
        if line.startswith(":"):
            continue
        field, _sep, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            event_name = value
        elif field == "data":
            data_parts.append(value)
    if data_parts:
        yield event_name, "\n".join(data_parts)
