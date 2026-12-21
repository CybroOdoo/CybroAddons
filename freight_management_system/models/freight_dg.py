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
#############################################################################
import re

from odoo import _

DG_PACKING_GROUPS = [('I', "I · great danger"), ('II', "II · medium danger"), ('III', "III · minor danger")]
DG_CARGO_TYPES = [('normal', "Normal"), ('dangerous', "Dangerous")]
SHIPMENT_CARGO_TYPES = [('normal', "Normal cargo"), ('dangerous', "Dangerous goods"), ('mixed', "Mixed cargo")]
DG_MANAGER_GROUP = 'freight_management_system.group_freight_dg_manager'

_UN_RE = re.compile(r'^UN\d{4}$')


def normalize_un_number(text):
    """'un 1263', '1263' and 'UN1263' all become 'UN1263'; anything else is returned as typed."""
    if not text:
        return text
    compact = re.sub(r'[\s\-]', '', text).upper()
    if re.fullmatch(r'\d{4}', compact):
        compact = 'UN' + compact
    return compact if _UN_RE.match(compact) else text.strip()


def is_valid_un_number(text):
    """Whether the text looks like a UN number (UN followed by four digits)."""
    return bool(text) and bool(_UN_RE.match(text))


def main_hazard_class(text):
    """The main UN class of a hazard class text: '6.1' -> '6', 'Class 3' -> '3'; '' when none."""
    match = re.search(r'\d', text or '')
    return match.group(0) if match else ''


def dg_field_labels(env):
    """User-facing names of the information a dangerous cargo line must have."""
    return {'freight_un_number': _("UN number"), 'freight_proper_shipping_name': _("proper shipping name"),
            'freight_hazard_class': _("hazard class")}
