# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

CREW_ROLES = ('driver', 'escort')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    pharma_dl_20b = fields.Char(
        string='Drug Licence (20B / 20)',
        help='Wholesale (or retail) drug licence number for drugs other than '
             'those in Schedules C, C(1) and X. Printed on delivery challans.')
    pharma_dl_21b = fields.Char(
        string='Drug Licence (21B / 21)',
        help='Wholesale (or retail) drug licence number for drugs in '
             'Schedules C and C(1), e.g. vaccines and sera.')
    pharma_dl_valid_until = fields.Date(string='Drug Licence Valid Until')

    transport_contract_ids = fields.One2many(
        'pharma.transport.contract', 'transporter_id', string='Transport Contracts')
    transport_contract_count = fields.Integer(compute='_compute_transport_contract_count')

    transport_role = fields.Selection([
        ('transporter', 'Transporter'),
        ('driver', 'Driver'),
        ('escort', 'Escort / Co-driver'),
        ('none', 'No'),
    ], default='none', tracking=True,
        help='Transporter: a carrier that can carry shipments under a transport '
             'contract. Driver / Escort: a person of a transporter who can crew '
             'its vehicles. No: the contact has no part in transport.')

    # Transport personnel qualification (drivers and escorts of a transporter)
    driving_licence_number = fields.Char(string='Driving Licence No.', tracking=True)
    driving_licence_class = fields.Char(
        string='Licence Class', help='Vehicle classes the licence covers, e.g. LMV, HGMV, transport.')
    driving_licence_valid_until = fields.Date(string='Licence Valid Until', tracking=True)
    cold_chain_trained = fields.Boolean(
tracking=True,
        help='Trained to handle temperature-controlled consignments '
             '(reefer operation, door-open discipline, logger handling).')
    background_check_date = fields.Date(tracking=True)
    background_check_valid_until = fields.Date(
tracking=True,
        help='Police or background verification. Required for high-security consignments.')
    background_check_required = fields.Boolean(
        compute='_compute_background_check_required',
        help='The transporter has a High Security contract: its drivers and '
             'escorts need a recorded background check.')
    transport_document_ids = fields.Many2many(
        'ir.attachment', 'res_partner_transport_doc_rel', 'partner_id', 'attachment_id',
        string='Qualification Documents',
        help='Copies of the licence, training certificates and verification.')
    transport_qualification_state = fields.Selection([
        ('qualified', 'Qualified'),
        ('expiring', 'Expiring Soon'),
        ('not_qualified', 'Not Qualified'),
    ], compute='_compute_transport_qualification', string='Qualification')
    transport_qualification_issues = fields.Text(
        compute='_compute_transport_qualification', string='Qualification Issues')

    QUALIFICATION_WARNING_DAYS = 30

    @api.depends('transport_role', 'parent_id')
    def _compute_background_check_required(self):
        for partner in self:
            partner.background_check_required = partner._pharma_high_security_crew()

    def _pharma_high_security_crew(self):
        """Driver or escort of a transporter with a draft or active High
        Security contract."""
        self.ensure_one()
        if self.transport_role not in CREW_ROLES or not self.commercial_partner_id \
                or self.commercial_partner_id == self:
            return False
        return bool(self.env['pharma.transport.contract'].sudo().search_count([
            ('transporter_id', '=', self.commercial_partner_id.id),
            ('service_high_security', '=', True),
            ('state', 'in', ('draft', 'active')),
        ], limit=1))

    @api.constrains('background_check_date', 'background_check_valid_until',
                    'transport_role', 'parent_id')
    def _check_background_verification(self):
        """The check is done in the past and is valid after it was done; the
        crew of a High Security transporter must have one."""
        today = fields.Date.context_today(self)
        for partner in self:
            done, until = partner.background_check_date, partner.background_check_valid_until
            if done and done > today:
                raise ValidationError(self.env._(
                    'The background check date of %s cannot be in the future.', partner.name))
            if done and until and until <= done:
                raise ValidationError(self.env._(
                    'The background check of %s must be valid until a date after it was done.',
                    partner.name))
            if until and not done:
                raise ValidationError(self.env._(
                    'Enter the date the background check of %s was done.', partner.name))
            if partner._pharma_high_security_crew() and not (done and until):
                raise ValidationError(self.env._(
                    '%(person)s crews for %(transporter)s, which has a High Security '
                    'contract: enter the background check date and its validity.',
                    person=partner.name, transporter=partner.commercial_partner_id.name))

    @api.depends('transport_role', 'driving_licence_number', 'driving_licence_valid_until',
                 'background_check_valid_until')
    def _compute_transport_qualification(self):
        today = fields.Date.context_today(self)
        soon = today + timedelta(days=self.QUALIFICATION_WARNING_DAYS)
        for partner in self:
            if partner.transport_role not in CREW_ROLES:
                partner.transport_qualification_state = False
                partner.transport_qualification_issues = False
                continue
            issues = partner._pharma_crew_issues(today)
            partner.transport_qualification_issues = '\n'.join(issues) or False
            if issues:
                partner.transport_qualification_state = 'not_qualified'
            elif partner._pharma_crew_issues(soon):
                partner.transport_qualification_state = 'expiring'
            else:
                partner.transport_qualification_state = 'qualified'

    def _pharma_crew_issues(self, until, cold_chain=False, high_security=False):
        """Reasons this person cannot crew a consignment that runs until the
        given date (empty list when qualified)."""
        self.ensure_one()
        _ = self.env._
        issues = []
        if self.transport_role not in CREW_ROLES:
            return [self.env._('not registered as a driver or escort')]
        if self.transport_role == 'driver':
            if not self.driving_licence_number:
                issues.append(self.env._('no driving licence recorded'))
            elif not self.driving_licence_valid_until or self.driving_licence_valid_until < until:
                issues.append(self.env._('driving licence expired or expiring before delivery'))
        if cold_chain and not self.cold_chain_trained:
            issues.append(self.env._('not cold-chain trained'))
        if high_security and (not self.background_check_valid_until
                              or self.background_check_valid_until < until):
            issues.append(self.env._('background check missing or expired'))
        return issues

    def _compute_transport_contract_count(self):
        for partner in self:
            partner.transport_contract_count = len(partner.transport_contract_ids)

    def _pharma_refresh_shipment_contracts(self):
        """Look up the contract of the shipments of these transporters that
        have not left yet."""
        if not self:
            return
        self.env['pharma.shipment'].sudo().search([
            ('transporter_id', 'child_of', self.ids),
            ('state', 'in', ('draft', 'ready')),
        ])._refresh_transport_contract()

    def action_view_transport_contracts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'pharma_dispatch.pharma_transport_contract_action')
        action['domain'] = [('transporter_id', '=', self.id)]
        action['context'] = {'default_transporter_id': self.id}
        return action

    def _pharma_gst_state_code(self):
        """Two-digit GST state code: the state's TIN when the Indian
        localisation is installed, otherwise the first two digits of the GSTIN."""
        self.ensure_one()
        state = self.state_id
        if state and 'l10n_in_tin' in state._fields and state.l10n_in_tin:
            return state.l10n_in_tin
        vat = (self.vat or '').strip()
        return vat[:2] if len(vat) == 15 and vat[:2].isdigit() else ''
