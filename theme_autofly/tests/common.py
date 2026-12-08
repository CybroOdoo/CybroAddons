# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

import base64
import io

from PIL import Image


def _png_b64():
    buf = io.BytesIO()
    Image.new('RGB', (4, 4), 'red').save(buf, format='PNG')
    return base64.b64encode(buf.getvalue())


def _binary_value_class():
    try:
        from odoo.orm.fields_binary import BinaryValue
    except ImportError:  # pragma: no cover
        from odoo.fields import BinaryValue
    return BinaryValue


def make_image(env):
    """Return a value accepted by the Image fields of this Odoo version.

    Odoo 20 refuses plain bytes ("use BinaryValue instead of bytes"), so the
    value is wrapped in BinaryValue; every candidate is validated against the
    real field before it is returned.
    """
    raw = _png_b64()
    field = env['car.brand']._fields['image']
    BinaryValue = _binary_value_class()
    builders = (
        lambda: BinaryValue(raw),
        lambda: BinaryValue(raw.decode()),
        lambda: raw.decode(),
    )
    last_error = None
    for build in builders:
        try:
            value = build()
            field.convert_to_cache(value, env['car.brand'])
            return value
        except Exception as error:  # noqa: BLE001
            last_error = error
    raise last_error
