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

from odoo import _, _lt, api, fields, models
from odoo.exceptions import UserError

from .freight_dg import main_hazard_class

# the rules each mode follows (all of them build on the UN Recommendations: every substance has a UN number)
DG_REGULATIONS = {
    'air': _lt("IATA Dangerous Goods Regulations (based on the ICAO Technical Instructions)"),
    'ocean': _lt("IMDG Code (under SOLAS)"),
    'ftl': _lt("ADR (Europe) · CMVR and Hazardous Chemical Rules (India)"),
    'ltl': _lt("ADR (Europe) · CMVR and Hazardous Chemical Rules (India)"),
    'last_mile': _lt("ADR (Europe) · CMVR and Hazardous Chemical Rules (India)"),
    'rail': _lt("RID (Europe) · national railway rules"),
}
PERMIT_KINDS = [('peso', "PESO licence (explosives, gases)"), ('aerb', "AERB approval (radioactive)"),
                ('dgft', "DGFT licence / authorisation"), ('other', "Other permit")]
DG_PAPER_STATUS = [('done', "Received"), ('missing', "Missing"), ('na', "N/A")]


class StockPickingDG(models.Model):
    """Dangerous goods compliance of a shipment: the declaration, the packing papers and the permits."""
    _inherit = 'stock.picking'

    freight_dg_regulation = fields.Char(compute='_compute_freight_dg_regulation', string="Regulation")
    # the shipper's signed declaration
    freight_dg_signer = fields.Char(string="Declaration Signed By", copy=False, tracking=True)
    freight_dg_signer_cert = fields.Char(string="Signer's DG Training Certificate", copy=False,
                                         help="For example the IATA DGR certificate number for air.")
    freight_dg_signer_cert_expiry = fields.Date(string="Certificate Valid Until", copy=False)
    freight_dg_declaration_date = fields.Date(string="Declaration Date", copy=False)
    freight_dg_declaration_status = fields.Selection(
        DG_PAPER_STATUS + [('expired', "Certificate expired")], compute='_compute_freight_dg_declaration_status',
        string="DG Declaration")
    # packing certificates
    freight_dgpack_file = fields.Binary("Container Packing Certificate", attachment=True, copy=False)
    freight_dgpack_filename = fields.Char(copy=False)
    freight_dgpack_status = fields.Selection(DG_PAPER_STATUS, compute='_compute_freight_dg_paper_status',
                                             string="Container Packing Status")
    freight_dgun_file = fields.Binary("UN Packaging Certificate", attachment=True, copy=False)
    freight_dgun_filename = fields.Char(copy=False)
    freight_dgun_status = fields.Selection(DG_PAPER_STATUS, compute='_compute_freight_dg_paper_status',
                                           string="UN Packaging Status")
    freight_permit_ids = fields.One2many('freight.dg.permit', 'picking_id', string="Permits", copy=False)
    freight_permit_hint = fields.Char(compute='_compute_freight_permit_hint', string="Permits To Check")

    # ------------------------------------------------------------------
    def _freight_dg_modes(self):
        """Every mode the cargo travels by (the legs of an intermodal shipment, else the shipment's mode)."""
        self.ensure_one()
        modes = [leg.mode for leg in self.freight_leg_ids] or [self.freight_mode]
        return [m for m in dict.fromkeys(modes) if m]

    @api.depends('freight_mode', 'freight_leg_ids.mode', 'freight_is_hazardous')
    def _compute_freight_dg_regulation(self):
        for picking in self:
            rules = [DG_REGULATIONS[m] for m in picking._freight_dg_modes() if m in DG_REGULATIONS]
            picking.freight_dg_regulation = " · ".join(dict.fromkeys(str(r) for r in rules)) \
                if picking.freight_is_hazardous else False

    @api.depends('freight_is_hazardous', 'freight_dg_signer', 'freight_dg_signer_cert',
                 'freight_dg_signer_cert_expiry', 'freight_dg_declaration_date')
    def _compute_freight_dg_declaration_status(self):
        for picking in self:
            if not picking.freight_is_hazardous:
                picking.freight_dg_declaration_status = 'na'
            elif not (picking.freight_dg_signer and picking.freight_dg_signer_cert
                      and picking.freight_dg_signer_cert_expiry and picking.freight_dg_declaration_date):
                picking.freight_dg_declaration_status = 'missing'
            elif picking.freight_dg_signer_cert_expiry < picking.freight_dg_declaration_date:
                # the training had run out when the declaration was signed
                picking.freight_dg_declaration_status = 'expired'
            else:
                picking.freight_dg_declaration_status = 'done'

    @api.depends('freight_is_hazardous', 'freight_dgpack_file', 'freight_dgun_file', 'freight_mode',
                 'freight_leg_ids.mode')
    def _compute_freight_dg_paper_status(self):
        for picking in self:
            hazardous = picking.freight_is_hazardous
            by_sea = 'ocean' in picking._freight_dg_modes()
            picking.freight_dgun_status = 'na' if not hazardous else ('done' if picking.freight_dgun_file else 'missing')
            picking.freight_dgpack_status = 'na' if not (hazardous and by_sea) else (
                'done' if picking.freight_dgpack_file else 'missing')

    @api.depends('freight_is_hazardous', 'move_ids.freight_hazard_class', 'move_ids.freight_cargo_type',
                 'pickup_partner_id.country_id', 'partner_id.country_id')
    def _compute_freight_permit_hint(self):
        for picking in self:
            if not picking.freight_is_hazardous:
                picking.freight_permit_hint = False
                continue
            classes = {main_hazard_class(m.freight_hazard_class) for m in picking.move_ids
                       if m.freight_cargo_type == 'dangerous'} - {''}
            india = any(c.code == 'IN' for c in (picking.pickup_partner_id.country_id | picking.partner_id.country_id))
            hints = []
            if india and classes & {'1', '2'}:
                hints.append(_("PESO licence (classes 1 and 2)"))
            if india and '7' in classes:
                hints.append(_("AERB approval (class 7)"))
            if india and classes & {'3', '6', '8'}:
                hints.append(_("DGFT restrictions for some chemicals"))
            if not hints:
                hints.append(_("Import and export permits of the countries involved, where required"))
            picking.freight_permit_hint = "; ".join(str(h) for h in hints)

    def _freight_extra_customer_docs(self):
        docs = super()._freight_extra_customer_docs()
        if self.freight_is_hazardous:
            docs.append({'label': _("DG declaration (signer, training certificate and date)"), 'description': ''})
            if self.freight_dgun_status != 'na':
                docs.append({'label': _("UN Packaging Certificate"), 'description': ''})
            if self.freight_dgpack_status != 'na':  # only hazardous cargo by sea
                docs.append({'label': _("Container Packing Certificate"), 'description': ''})
        return [{**doc, 'label': str(doc['label']), 'description': str(doc['description'])} for doc in docs]

    def _freight_missing_customer_docs(self):
        missing = super()._freight_missing_customer_docs()
        if self.freight_is_hazardous:
            if self.freight_dg_declaration_status == 'missing':
                missing.append(_("DG declaration (signer, training certificate and date)"))
            elif self.freight_dg_declaration_status == 'expired':
                missing.append(_("DG declaration: the signer's training certificate had expired when it was signed"))
            if self.freight_dgun_status == 'missing':
                missing.append(_("UN Packaging Certificate"))
            if self.freight_dgpack_status == 'missing':
                missing.append(_("Container Packing Certificate"))
        return missing

    # ------------------------------------------------------------------
    # DG handling surcharge: one line while the cargo is dangerous
    # ------------------------------------------------------------------
    def _freight_sync_dg_surcharge(self):
        Surcharge = self.env['freight.surcharge'].with_context(freight_handling_sync=True)
        product = self.env.ref('freight_management_system.product_charge_dg')
        for picking in self.filtered('is_freight'):
            company = picking.company_id
            amount = company.freight_dg_surcharge
            line = picking.freight_surcharge_ids.filtered(lambda s: s.source == 'dg')[:1]
            if not picking.freight_is_hazardous or amount <= 0:
                line.unlink()
                continue
            vals = {'amount': amount, 'currency_id': company.currency_id.id, 'name': _("Dangerous goods handling"),
                    'basis': _("Dangerous goods: %s", picking.freight_dg_regulation or _("see the regulation"))}
            if line:
                if not line.locked:
                    line.write(vals)
            else:
                Surcharge.create(dict(vals, picking_id=picking.id, product_id=product.id, source='dg'))
        return True

    def _freight_sync_customs_surcharge(self):
        res = super()._freight_sync_customs_surcharge()
        self._freight_sync_dg_surcharge()
        return res


class FreightDgPermit(models.Model):
    """A permit or licence covering the dangerous cargo of a shipment (PESO, AERB, DGFT...)."""
    _name = 'freight.dg.permit'
    _description = "Dangerous Goods Permit"
    _order = 'picking_id, id'

    picking_id = fields.Many2one('stock.picking', required=True, ondelete='cascade', index=True,
                                 domain=[('is_freight', '=', True)])
    kind = fields.Selection(PERMIT_KINDS, string="Permit", required=True, default='peso')
    number = fields.Char(string="Number", required=True)
    expiry = fields.Date(string="Valid Until")
    file = fields.Binary(string="Copy", attachment=True)
    filename = fields.Char()
    status = fields.Selection([('valid', "Valid"), ('expiring', "Expiring"), ('expired', "Expired")],
                              compute='_compute_status')

    @api.depends('expiry')
    def _compute_status(self):
        today = fields.Date.context_today(self)
        for permit in self:
            if not permit.expiry:
                permit.status = 'valid'
            elif permit.expiry < today:
                permit.status = 'expired'
            elif permit.expiry <= today + timedelta(days=30):
                permit.status = 'expiring'
            else:
                permit.status = 'valid'


class PurchaseOrderDG(models.Model):
    """The carrier's acceptance of dangerous cargo: it can refuse a shipment that does not comply."""
    _inherit = 'purchase.order'

    freight_dg_acceptance = fields.Selection(
        [('pending', "Acceptance pending"), ('accepted', "Carrier accepted"), ('refused', "Carrier refused")],
        string="DG Acceptance", default='pending', copy=False, tracking=True,
        help="Dangerous cargo goes through the carrier's acceptance check. A refused quote cannot be booked.")
    freight_dg_acceptance_note = fields.Char(string="Acceptance Note", copy=False)
    freight_dg_cargo = fields.Boolean(related='freight_shipment_id.freight_is_hazardous', string="Dangerous Cargo")

    def action_freight_dg_set_acceptance(self, status, note=''):
        """Record whether the carrier accepted, refused or has not yet answered for the dangerous cargo."""
        for order in self:
            if status not in ('pending', 'accepted', 'refused'):
                raise UserError(_("Unknown acceptance status."))
            order.write({'freight_dg_acceptance': status, 'freight_dg_acceptance_note': note or False})
            order.message_post(body=_("Dangerous goods: %(status)s %(note)s",
                                      status=dict(order._fields['freight_dg_acceptance'].selection)[status],
                                      note=f"({note})" if note else ""))
        return True

    def action_freight_book(self):
        """Book the quote unless the carrier refused the dangerous cargo."""
        for order in self:
            if order.freight_dg_cargo and order.freight_dg_acceptance == 'refused':
                raise UserError(_(
                    "%s refused this dangerous cargo: choose another carrier, or reset the acceptance if the "
                    "carrier changed its mind.", order.partner_id.name))
        return super().action_freight_book()
