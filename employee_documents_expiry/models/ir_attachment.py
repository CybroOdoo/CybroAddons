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
from odoo import fields, models


class IrAttachment(models.Model):
    """Extend ir.attachment to link attached employee documents."""
    _inherit = 'ir.attachment'

    doc_attach_ids = fields.Many2many(
        'hr.employee.document',
        'hr_employee_document_ir_attachment_rel',
        'attachment_id',
        'document_id',
        string="Employee Documents",
        help="Employee documents associated with this attachment.",
    )
