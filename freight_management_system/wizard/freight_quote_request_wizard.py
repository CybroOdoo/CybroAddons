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
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.freight_management_system.models.freight_dg import DG_MANAGER_GROUP


class FreightQuoteRequestWizard(models.TransientModel):
    """Choose which carriers get a quote request, for the shipment or each of its legs."""
    _name = 'freight.quote.request.wizard'
    _description = "Request Carrier Quotes"

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, readonly=True)
    leg_id = fields.Many2one('freight.leg', string="Leg", readonly=True,
                             help="Set when the request is for a single leg.")
    min_rating = fields.Float(string="Minimum Rating", digits=(2, 1), readonly=True)
    can_override = fields.Boolean(compute='_compute_can_override')
    line_ids = fields.One2many('freight.quote.request.wizard.line', 'wizard_id', string="Carriers")

    @api.depends_context('uid')
    def _compute_can_override(self):
        allowed = self.env.user.has_group('stock.group_stock_manager') or self.env.user.has_group(DG_MANAGER_GROUP)
        for wizard in self:
            wizard.can_override = allowed

    @api.model
    def _open(self, picking, leg=None, through=False):
        """The window action; context keys feed ``default_get``."""
        picking.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Choose carriers · %s", leg.display_name if leg else picking.name),
            'res_model': self._name,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_picking_id': picking.id, 'default_leg_id': leg.id if leg else False,
                        'freight_through_only': through},
        }

    @api.model
    def _sections(self, picking, leg, through_only):
        """(label, leg, through) for every set of carriers to choose: one per open leg, and the whole journey."""
        if not picking.freight_leg_ids:
            return [(_("Carriers for %s", picking.name), self.env['freight.leg'], False)]
        sections = []
        if leg:
            sections.append((leg.display_name, leg, False))
        elif not through_only:
            sections += [(line.display_name, line, False) for line in picking.freight_leg_ids if not line.booked_quote_id]
        if not leg and not picking.freight_fully_booked:
            sections.append((_("Whole shipment · one carrier for every leg"), self.env['freight.leg'], True))
        return sections

    @api.model
    def default_get(self, fields_list):
        """Propose the eligible carriers of the shipment or the leg."""
        values = super().default_get(fields_list)
        picking = self.env['stock.picking'].browse(values.get('picking_id'))
        if not picking:
            return values
        leg = self.env['freight.leg'].browse(values.get('leg_id'))
        through_only = bool(self.env.context.get('freight_through_only'))
        values['min_rating'] = self.env['res.partner']._freight_min_rating()
        commands = []
        for sequence, (label, section_leg, through) in enumerate(self._sections(picking, leg, through_only)):
            for item in picking._freight_carrier_candidates(section_leg, through=through):
                carrier = item['carrier']
                status = 'asked' if item['asked'] else 'eligible' if item['eligible'] else 'excluded'
                reasons = [_("Already has a quote request")] if item['asked'] else item['reasons']
                commands.append(Command.create({
                    'section': label, 'section_sequence': sequence, 'leg_id': section_leg.id,
                    'through': through, 'carrier_id': carrier.id, 'status': status,
                    'preferred': item['preferred'], 'no_mode': item['no_mode'], 'locked': item['locked'] and not item['asked'],
                    'dg_locked': item['dg_locked'] and not item['asked'],
                    'reasons': "; ".join(reasons), 'warnings': "; ".join(item['warnings']),
                    # the whole-journey request is optional: it is never ticked for you
                    'selected': status == 'eligible' and not through,
                }))
        values['line_ids'] = commands
        return values

    def action_send(self):
        """Send the request for a price to the selected carriers."""
        self.ensure_one()
        chosen = self.line_ids.filtered(lambda line: line.selected and line.status != 'asked')
        if not chosen:
            raise UserError(_("Select at least one carrier to ask."))
        picking = self.picking_id
        orders = self.env['purchase.order']
        # one selection per leg (and one for the whole shipment): the same carrier may be asked on several
        for key in dict.fromkeys((line.leg_id.id, line.through) for line in chosen):
            lines = chosen.filtered(lambda line: (line.leg_id.id, line.through) == key)
            orders |= picking._freight_request_quotes(
                self.env['freight.leg'].browse(key[0]), lines.carrier_id,
                overrides=lines.filtered('override_lock').carrier_id)
        if self.env.context.get('freight_console'):
            return {'type': 'ir.actions.act_window_close'}
        return picking.action_freight_view_quotes()


class FreightQuoteRequestWizardLine(models.TransientModel):
    """One carrier of the quote request, with whether it is asked and why it is or is not eligible."""
    _name = 'freight.quote.request.wizard.line'
    _description = "Request Carrier Quotes · Carrier"
    _order = 'section_sequence, preferred desc, status desc, id'

    wizard_id = fields.Many2one('freight.quote.request.wizard', required=True, ondelete='cascade')
    section = fields.Char(readonly=True)
    section_sequence = fields.Integer(readonly=True)
    leg_id = fields.Many2one('freight.leg', readonly=True)
    through = fields.Boolean(readonly=True)
    carrier_id = fields.Many2one('res.partner', string="Carrier", required=True, readonly=True)
    preferred = fields.Boolean(string="Preferred", readonly=True)
    rating = fields.Float(related='carrier_id.freight_rating', digits=(2, 1))
    status = fields.Selection([('eligible', "Eligible"), ('excluded', "Excluded"), ('asked', "Already asked")],
                              readonly=True)
    no_mode = fields.Boolean(readonly=True, help="The carrier has no transport mode set: it is shown with a reason, and may still be asked.")
    locked = fields.Boolean(readonly=True, help="No dangerous goods approval: needs an override.")
    dg_locked = fields.Boolean(readonly=True, help="Not approved for the dangerous goods of the shipment.")
    can_override = fields.Boolean(compute='_compute_can_override')

    @api.depends('dg_locked')
    @api.depends_context('uid')
    def _compute_can_override(self):
        user = self.env.user
        dg_manager, stock_manager = user.has_group(DG_MANAGER_GROUP), user.has_group('stock.group_stock_manager')
        for line in self:
            line.can_override = dg_manager if line.dg_locked else (stock_manager or dg_manager)
    reasons = fields.Char(string="Why excluded", readonly=True)
    warnings = fields.Char(string="Warnings", readonly=True)
    selected = fields.Boolean(string="Ask")
    override_lock = fields.Boolean(
        string="Override", help="Ask this carrier despite its missing dangerous goods approval (dangerous goods managers).")
