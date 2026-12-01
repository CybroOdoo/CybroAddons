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
from odoo import api, fields, models


class EmployeeChecklist(models.Model):
    """Model to configure employee document checklist types."""
    _name = 'employee.checklist'
    _inherit = 'mail.thread'
    _description = "Employee Checklist"

    name = fields.Char(string='Document Name', copy=False, required=True,
                       help="Name of the checklist document item.")
    document_type = fields.Selection([('entry', 'Entry Process'),
                                      ('exit', 'Exit Process'),
                                      ('other', 'Other')],
                                     string='Checklist Type', required=True,
                                     help="Category of the checklist item (Entry, Exit, or Other).")

    @api.depends('document_type', 'name')
    def _compute_display_name(self):
        """Compute the display name based on document type."""
        suffix_map = {
            'entry': 'en',
            'exit': 'ex',
            'other': 'ot',
        }
        for rec in self:
            suffix = suffix_map.get(rec.document_type)
            if suffix and rec.name:
                rec.display_name = f"{rec.name} - {suffix}"
            else:
                rec.display_name = rec.name
