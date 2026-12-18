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
from __future__ import annotations

from odoo import api, fields, models, Command, _
from odoo.exceptions import AccessError


class HospitalInvoiceMixin(models.AbstractModel):
    """Shared invoicing behaviour of the documents hospital services are
    billed from (appointment, OPD, IPD, prescription, lab request).

    Inheriting models set ``_hospital_invoice_field`` (the ``account.move``
    field linking an invoice back to them) and ``_hospital_billing_type``,
    declare the matching ``invoice_ids`` One2many, and implement
    ``_hospital_prepare_invoice_lines`` with their own pricing.
    """

    _name = 'hospital.invoice.mixin'
    _description = 'Hospital Invoicing Mixin'

    _hospital_invoice_field: str = ''
    _hospital_billing_type: str = 'other'

    invoice_count = fields.Integer(
        compute='_compute_invoice_count',
        string='Total Invoices',
    )

    # Inheriting models declare ``invoice_ids``; the mixin itself has none.
    @api.depends(lambda self: ['invoice_ids'] if self._hospital_invoice_field else [])
    def _compute_invoice_count(self):
        """Compute the total number of customer invoices linked to this record."""
        # Clinical staff without accounting rights see this count on their
        # boards: only the number is exposed, never the invoices themselves.
        field = self._hospital_invoice_field
        counts = dict(self.env['account.move'].sudo()._read_group(
            [(field, 'in', self._origin.ids)], [field], ['__count'],
        ))
        for rec in self:
            rec.invoice_count = counts.get(rec._origin, 0)

    def _hospital_prepare_invoice_lines(self) -> list[dict]:
        """Invoice line values (name, quantity, price_unit, product_id when
        available) charged for this document."""
        return []

    def _hospital_prepare_invoice_values(self) -> dict:
        """Values of the draft customer invoice billing this document."""
        self.ensure_one()
        return {
            'move_type': 'out_invoice',
            'partner_id': self.patient_id.partner_id.id,
            'company_id': self.company_id.id,
            'hospital_patient_id': self.patient_id.id,
            'hospital_billing_type': self._hospital_billing_type,
            self._hospital_invoice_field: self.id,
            'invoice_line_ids': [
                Command.create(line_vals)
                for line_vals in self._hospital_prepare_invoice_lines()
            ],
        }

    def action_create_invoice(self):
        """Create a draft customer invoice for this document and open it."""
        self.ensure_one()
        if not (self.env.su or self.env.is_admin() or
                self.env.user.has_group('medico_hospital_management.group_hospital_billing') or
                self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
            raise AccessError(_("Only hospital billing officers and managers can create invoices."))
        invoice = self.env['account.move'].with_company(self.company_id).create(
            self._hospital_prepare_invoice_values()
        )
        return {
            'type': 'ir.actions.act_window',
            'name': _('Invoice'),
            'res_model': 'account.move',
            'res_id': invoice.id,
            'views': [(False, 'form')],
            'context': {'default_move_type': 'out_invoice'},
        }

    def action_view_invoices(self):
        """List the invoices billed from this document."""
        self.ensure_one()
        if not (self.env.su or self.env.is_admin() or
                self.env.user.has_group('medico_hospital_management.group_hospital_billing') or
                self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
            raise AccessError(_("Only hospital billing officers and managers can view invoices."))
        field = self._hospital_invoice_field
        return {
            'type': 'ir.actions.act_window',
            'name': _('Invoices'),
            'res_model': 'account.move',
            'views': [
                (self.env.ref('account.view_out_invoice_tree').id, 'list'),
                (self.env.ref('account.view_move_form').id, 'form'),
            ],
            'domain': [(field, '=', self.id)],
            'context': {
                'default_move_type': 'out_invoice',
                'default_hospital_billing_type': self._hospital_billing_type,
                'default_hospital_patient_id': self.patient_id.id,
                'default_partner_id': self.patient_id.partner_id.id,
                f'default_{field}': self.id,
            },
        }
