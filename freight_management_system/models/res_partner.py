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
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .freight_access import can_maintain_carrier_dg


class ResPartner(models.Model):
    """Carriers are vendors flagged as freight carriers."""
    _inherit = 'res.partner'

    is_freight_carrier = fields.Boolean(string="Freight Carrier", index=True)
    freight_rating = fields.Float(string="Carrier Rating", digits=(2, 1), help="Rating out of 5.")
    freight_preferred = fields.Boolean(
        string="Preferred Carrier", help="Preferred carriers are listed first when choosing who to ask for quotes.")
    freight_mode_ids = fields.Many2many(
        'freight.transport.mode', 'res_partner_freight_mode_rel', 'partner_id', 'mode_id',
        string="Transport Modes", default=lambda self: self.env['freight.transport.mode'].search([]),
        help="The modes this carrier serves. Quote requests only suggest carriers that serve the mode.")
    freight_country_ids = fields.Many2many(
        'res.country', 'res_partner_freight_country_rel', 'partner_id', 'country_id',
        string="Countries Covered",
        help="Countries this carrier picks up in or delivers to. Leave empty for no restriction.")
    dg_approved = fields.Boolean(
        string="Approved for Dangerous Goods", tracking=True,
        help="Quote requests for dangerous goods only suggest carriers that are approved.")
    dg_approved_class_ids = fields.Many2many(
        'freight.dg.class', 'res_partner_dg_class_rel', 'partner_id', 'class_id', string="Approved Classes",
        help="The hazard classes this carrier may carry. Empty: every class.")
    dg_license_number = fields.Char(string="DG Licence No.")
    dg_license_file = fields.Binary(string="DG Licence Copy", attachment=True, copy=False,
                                    help="The carrier's dangerous goods licence: kept on the carrier.")
    dg_license_filename = fields.Char(copy=False)
    dg_license_expiry = fields.Date(string="DG Licence Expiry", tracking=True)
    dg_approved_transport_mode_ids = fields.Many2many(
        'freight.transport.mode', 'res_partner_dg_mode_rel', 'partner_id', 'mode_id',
        string="DG Transport Modes",
        help="The modes this carrier may carry dangerous goods by. Empty: every mode the carrier serves.")
    is_dg_manager = fields.Boolean(compute='_compute_is_dg_manager')
    dg_license_status = fields.Selection(
        [('valid', "Valid"), ('expiring', "Expiring"), ('expired', "Expired"), ('none', "Not recorded")],
        compute='_compute_dg_license_status', string="DG Licence")
    freight_load_count = fields.Integer(compute='_compute_freight_scorecard', string="Loads")
    freight_on_time_rate = fields.Float(compute='_compute_freight_scorecard', string="On-time %")
    freight_is_broker = fields.Boolean(
        string="Customs Broker (CHA)", help="A customs house agent we can subcontract clearance to.")

    @api.constrains('freight_rating')
    def _check_freight_rating(self):
        """Ensure carrier rating stays between 0 and 5."""
        for partner in self:
            if partner.freight_rating < 0 or partner.freight_rating > 5:
                raise ValidationError(_("Carrier rating must be between 0 and 5."))

    @api.model
    def _freight_min_rating(self):
        """The lowest carrier rating suggested for a quote request (0 = no minimum)."""
        return self.env['ir.config_parameter'].sudo().get_float('freight_management_system.min_carrier_rating', 0.0)

    _DG_FIELDS = {'dg_approved', 'dg_approved_class_ids', 'dg_license_number', 'dg_license_expiry',
                  'dg_approved_transport_mode_ids', 'dg_license_file', 'dg_license_filename'}

    @api.depends_context('uid')
    def _compute_is_dg_manager(self):
        allowed = can_maintain_carrier_dg(self.env)
        for partner in self:
            partner.is_dg_manager = allowed

    @api.depends('dg_license_expiry')
    def _compute_dg_license_status(self):
        today = fields.Date.context_today(self)
        for partner in self:
            expiry = partner.dg_license_expiry
            if not expiry:
                partner.dg_license_status = 'none'
            elif expiry < today:
                partner.dg_license_status = 'expired'
            elif expiry <= today + timedelta(days=30):
                partner.dg_license_status = 'expiring'
            else:
                partner.dg_license_status = 'valid'

    @api.constrains('dg_approved', 'dg_license_number', 'dg_license_expiry', 'dg_license_file')
    def _check_dg_license(self):
        """A carrier is only approved for dangerous goods with its licence on file."""
        for partner in self.filtered('dg_approved'):
            missing = [label for label, value in (
                (_("licence number"), partner.dg_license_number), (_("licence expiry date"), partner.dg_license_expiry),
                (_("copy of the licence"), partner.dg_license_file)) if not value]
            if missing:
                raise ValidationError(_(
                    "%(carrier)s cannot be approved for dangerous goods without its licence: add the %(missing)s.",
                    carrier=partner.display_name, missing=", ".join(missing)))

    def _check_dg_rights(self, vals):
        """A carrier's dangerous goods approval is entered by a salesperson, a document verifier or the head."""
        if self._DG_FIELDS & vals.keys() and not can_maintain_carrier_dg(self.env):
            raise AccessError(_("Only a salesperson or a Document Verifier can change a carrier's dangerous goods approval."))

    @api.model_create_multi
    def create(self, vals_list):
        """Check the dangerous goods rights before creating the partner."""
        for vals in vals_list:
            self._check_dg_rights(vals)
        return super().create(vals_list)

    def write(self, vals):
        """Check the dangerous goods rights before saving the partner."""
        self._check_dg_rights(vals)
        return super().write(vals)

    def _freight_dg_assessment(self, dg):
        """Why this carrier cannot carry the dangerous goods ``dg`` (``{'classes', 'modes'}``): ``(reasons, warnings)``."""
        self.ensure_one()
        reasons, warnings = [], []
        if not self.dg_approved:
            return [_("Not approved for dangerous goods")], warnings
        if self.dg_license_status == 'expired':
            reasons.append(_("DG licence expired on %s", self.dg_license_expiry))
        elif self.dg_license_status == 'none':
            warnings.append(_("No DG licence expiry recorded"))
        elif self.dg_license_status == 'expiring':
            warnings.append(_("DG licence expires on %s", self.dg_license_expiry))
        approved = {c.code for c in self.dg_approved_class_ids}
        if approved:
            approved_main = {code[:1] for code in approved}
            missing = sorted(c for c in dg['classes'] if c not in approved_main)
            if missing:
                reasons.append(_("Not approved for dangerous goods class %s", ", ".join(missing)))
        if self.dg_approved_transport_mode_ids:
            allowed = set(self.dg_approved_transport_mode_ids.mapped('code'))
            names = dict(self.env['freight.transport.mode']._fields['code']._description_selection(self.env))
            missing = [names.get(m, m) for m in sorted(set(dg['modes']) - allowed)]
            if missing:
                reasons.append(_("Not approved to carry dangerous goods by %s", ", ".join(missing)))
        return reasons, warnings

    def _freight_coverage_reasons(self, modes, origin=None, dest=None, through=False):
        """Why this carrier does not cover the route (mode, origin or destination country); empty when it does.

        The single coverage rule: the carrier list, the quote request and the recorded quote all use it.
        Unknown countries never exclude, and a carrier with no countries set covers every country.
        """
        self.ensure_one()
        reasons = []
        mode_labels = dict(self.env['freight.transport.mode']._fields['code']._description_selection(self.env))
        served = set(self.freight_mode_ids.mapped('code'))
        needed = set(modes)
        if not served:
            reasons.append(_("No transport mode set on the carrier"))
        elif not ((through and 'intermodal' in served) or needed <= served):
            missing = [mode_labels.get(m, m) for m in sorted(needed - served)]
            reasons.append(_("Does not serve %s", ", ".join(missing)))
        covered = self.freight_country_ids
        if covered:
            if origin and origin not in covered:
                reasons.append(_("Does not cover the origin (%s)", origin.name))
            if dest and dest not in covered:
                reasons.append(_("Does not cover the destination (%s)", dest.name))
        return reasons

    def _freight_carrier_assessment(self, modes, origin=None, dest=None, through=False, min_rating=None, dg=None):
        """Can this carrier be asked to quote? Returns ``{'eligible', 'locked', 'reasons', 'warnings'}``.

        ``modes`` are the mode codes the job needs; ``origin``/``dest`` are countries (or empty when
        unknown, which never excludes). A ``through`` job (a whole intermodal journey) suits a carrier
        serving Intermodal or every mode of the journey. A ``locked`` carrier (no dangerous goods approval)
        cannot be asked without an override.
        """
        self.ensure_one()
        if min_rating is None:
            min_rating = self._freight_min_rating()
        reasons, warnings = [], []
        served = set(self.freight_mode_ids.mapped('code'))
        coverage_reasons = self._freight_coverage_reasons(modes, origin, dest, through)
        reasons += coverage_reasons
        if not self.freight_rating:
            warnings.append(_("No rating recorded"))
        elif min_rating and self.freight_rating < min_rating:
            reasons.append(_("Rating %(rating).1f is below the minimum %(min).1f",
                             rating=self.freight_rating, min=min_rating))
        dg_locked = False
        if dg:
            dg_reasons, dg_warnings = self._freight_dg_assessment(dg)
            reasons += dg_reasons
            warnings += dg_warnings
            dg_locked = bool(dg_reasons)
        # a carrier that does not serve the mode is listed with the reason, and may still be picked by hand
        return {'eligible': not reasons, 'coverage_ok': not coverage_reasons, 'coverage_reasons': coverage_reasons,
                'no_mode': not served, 'locked': dg_locked, 'dg_locked': dg_locked,
                'reasons': reasons, 'warnings': warnings}

    def action_freight_portal_invite(self):
        """Open the standard "Grant portal access" wizard for this carrier's contacts."""
        action = self.env['ir.actions.actions']._for_xml_id('portal.partner_wizard_action')
        action['context'] = {'active_ids': self.ids, 'active_model': 'res.partner'}
        return action

    def _compute_freight_scorecard(self):
        carriers = self.filtered('is_freight_carrier')
        (self - carriers).freight_load_count = 0
        (self - carriers).freight_on_time_rate = 0.0
        if not carriers:
            return
        shipments = self.env['stock.picking'].search([
            ('is_freight', '=', True), ('freight_carrier_id', 'in', carriers.ids), ('state', '!=', 'cancel')])
        for carrier in carriers:
            mine = shipments.filtered(lambda s: s.freight_carrier_id == carrier)
            delivered = mine.filtered(lambda s: s.freight_stage == 'delivered' and s.date_done)
            with_eta = delivered.filtered('freight_eta')
            on_time = with_eta.filtered(lambda s: s.date_done <= s.freight_eta)
            carrier.freight_load_count = len(mine)
            carrier.freight_on_time_rate = 100.0 * len(on_time) / len(with_eta) if with_eta else 0.0

    freight_shipment_count = fields.Integer(compute='_compute_freight_shipment_count', string="Shipments")

    def _freight_shipment_domain(self):
        """The shipments of this partner as customer or as customs broker."""
        self.ensure_one()
        return ['&', ('is_freight', '=', True), '|', ('owner_id', '=', self.id), ('freight_broker_id', '=', self.id)]

    def _compute_freight_shipment_count(self):
        Picking = self.env['stock.picking']
        for partner in self:
            partner.freight_shipment_count = Picking.search_count(partner._freight_shipment_domain()) if partner.id else 0

    def action_freight_partner_shipments(self):
        """Open the shipments of this partner."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('freight_management_system.action_freight_shipments')
        action['domain'] = self._freight_shipment_domain()
        return action

    def action_freight_carrier_shipments(self):
        """Open the shipments carried by this carrier."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('freight_management_system.action_freight_shipments')
        action['domain'] = [('is_freight', '=', True), ('freight_carrier_id', '=', self.id)]
        return action
