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
"""Company setting deciding what happens when a customer license has expired."""
from odoo import fields, models

EXPIRED_LICENSE_ACTIONS = [
    ('block', 'Block'),
    ('warning', 'Warning'),
    ('none', 'No Action'),
]


class ResCompany(models.Model):
    """Adds the expired customer license action to the company."""
    _inherit = 'res.company'

    pharma_expired_license_action = fields.Selection(
        selection=EXPIRED_LICENSE_ACTIONS,
        string='Expired Customer License',
        default='block',
        required=True,
        help='What happens when a customer license has expired:\n'
             '- Block: sale orders cannot be confirmed and deliveries or '
             'shipments cannot be processed.\n'
             '- Warning: a warning is shown and the sale can continue; the '
             'confirmation is logged in the chatter.\n'
             '- No Action: the license expiry is not checked on sales.',
    )
