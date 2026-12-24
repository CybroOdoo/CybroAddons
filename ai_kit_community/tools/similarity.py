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
"""Vector storage and comparison without any required dependency.

numpy is used when the server has it; the plain Python path gives the same
ranking, only slower.
"""
import math
from array import array

try:
    import numpy
except ImportError:
    numpy = None

RRF_K = 60


def normalize(vector):
    """Scale a vector to length 1 so a dot product is a cosine similarity."""
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else list(vector)


def pack(vector):
    """Serialise a vector as 32-bit floats."""
    return array("f", vector).tobytes()


def unpack(data):
    values = array("f")
    values.frombytes(bytes(data))
    return values


def top_matches(query, rows, limit):
    """Rank stored vectors against ``query``.

    :param query: normalised vector
    :param rows: ``[(key, packed normalised vector)]``
    :returns: ``[(key, similarity)]``, best first; vectors of another size are skipped
    """
    width = len(query) * 4
    rows = [(key, data) for key, data in rows if data and len(data) == width]
    if not rows:
        return []
    if numpy is not None:
        matrix = numpy.frombuffer(b"".join(bytes(data) for _key, data in rows), dtype=numpy.float32)
        scores = matrix.reshape(len(rows), len(query)) @ numpy.asarray(query, dtype=numpy.float32)
        scored = zip((key for key, _data in rows), (float(score) for score in scores))
    else:
        reference = array("f", query)
        scored = (
            (key, sum(a * b for a, b in zip(reference, unpack(data))))
            for key, data in rows
        )
    return sorted(scored, key=lambda item: item[1], reverse=True)[:limit]


def fuse(rankings, limit):
    """Merge several rankings (lists of keys, best first) by reciprocal rank.

    A passage found by both the keyword search and the meaning search rises
    above one found by a single method.
    """
    scores = {}
    for ranking in rankings:
        for position, key in enumerate(ranking):
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + position + 1)
    return sorted(scores, key=lambda key: scores[key], reverse=True)[:limit]
