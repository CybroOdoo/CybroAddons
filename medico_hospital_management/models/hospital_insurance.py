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

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class HospitalInsuranceCompany(models.Model):
    """An insurer that can cover part of a patient's hospital invoice.

    Its default coverage percentage pre-fills the coverage of a hospital
    invoice linked to this insurer, and its contact (``partner_id``) is the
    customer of the insurer-share invoice generated when that invoice is
    posted.
    """

    _name = 'hospital.insurance.company'
    _description = 'Insurance Company'
    _order = 'name'

    name = fields.Char(string='Company Name', required=True, index='trigram')
    code = fields.Char(string='Code')
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Contact',
    )
    phone = fields.Char(string='Phone')
    email = fields.Char(string='Email')
    website = fields.Char(string='Website')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        index=True,
    )

    coverage_percentage = fields.Float(
        string='Default Coverage %',
        default=80.0,
        digits=(5, 2),
    )

    def action_archive(self):
        """Archive insurance companies (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to archive insurance companies."))
        return super().action_archive()

    def action_unarchive(self):
        """Unarchive insurance companies (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to unarchive insurance companies."))
        return super().action_unarchive()

    @api.model_create_multi
    def create(self, vals_list):
        """Give every new insurer a company contact to invoice."""
        insurers = super().create(vals_list)
        insurers._hospital_ensure_partner()
        return insurers

    def _hospital_ensure_partner(self) -> None:
        """Create a ``res.partner`` contact for insurers that have none yet.

        The contact is the customer of the insurer-share invoices, so it is
        created lazily when an insured invoice is posted for an insurer that
        predates this behaviour (or had its contact removed).
        """
        for insurer in self.filtered(lambda rec: not rec.partner_id):
            partner = self.env['res.partner'].create({
                'name': insurer.name,
                'email': insurer.email,
                'phone': insurer.phone,
                'website': insurer.website,
            })
            # Billing officers may only read insurers; linking the contact
            # they just created while posting an invoice is a technical side
            # effect, not an edit of the insurer.
            insurer.sudo().partner_id = partner

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used_in_invoices(self) -> None:
        """Block deletion of an insurer still referenced by hospital invoices.

        Keeps historical invoices' insurance details resolvable.
        """
        # Invoices of every company count, whatever the user's accounting
        # rights or allowed companies.
        if self.env['account.move'].sudo().search_count(
            [('hospital_insurance_company_id', 'in', self.ids)], limit=1
        ):
            raise UserError(_(
                "You cannot delete an insurance company that is used on "
                "hospital invoices."
            ))
