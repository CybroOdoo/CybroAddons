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
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_compare

from .freight_access import can_maintain_dg
from .freight_dg import (
    DG_CARGO_TYPES,
    DG_MANAGER_GROUP,
    DG_PACKING_GROUPS,
    dg_field_labels,
    is_valid_un_number,
    normalize_un_number,
)


class StockMove(models.Model):
    """Cargo lines of a freight shipment are plain stock moves.

    The commodity is a freight.commodity (backed by a hidden product), its class a
    freight.commodity.category; we only add the *measured* figures freight is billed on.
    """
    _inherit = 'stock.move'

    freight_commodity_id = fields.Many2one(
        'freight.commodity', string="Commodity", index=True,
        compute='_compute_freight_commodity', inverse='_inverse_freight_commodity',
        store=True, readonly=False,
        help="What is being shipped. The product of the line follows the commodity.")
    freight_package_type_id = fields.Many2one(
        'stock.package.type', string="Handling Unit",
        help="Handling unit of the cargo line (pallet, carton, crate...).")
    freight_weight = fields.Float(
        string="Total Weight (kg)", digits='Stock Weight',
        compute='_compute_freight_weight', store=True, readonly=False,
        help="Gross weight of the whole line (all pieces, packaging included). Fills in from the "
             "commodity; type the measured weight to override it.")
    freight_volume = fields.Float(
        string="Total Volume (m³)", digits='Volume',
        help="Space the whole line takes. Fills in from the commodity. Needed for LTL, shared "
             "ocean containers and air; optional for a full truck.",
        compute='_compute_freight_volume', store=True, readonly=False)

    freight_measured = fields.Boolean(
        string="Measured", compute='_compute_freight_measured', store=True, readonly=False,
        help="Weight and volume were typed in (measured), so they no longer follow the commodity and quantity.")

    # ---- dangerous goods: what this cargo line is, checked per shipment ----
    freight_cargo_type = fields.Selection(
        DG_CARGO_TYPES, string="Cargo Type", compute='_compute_freight_dg', store=True, readonly=False,
        help="Starts from the commodity. Correct it when this shipment's cargo differs from the commodity.")
    freight_un_number = fields.Char(string="UN Number", compute='_compute_freight_dg', store=True, readonly=False)
    freight_proper_shipping_name = fields.Char(
        string="Proper Shipping Name", compute='_compute_freight_dg', store=True, readonly=False)
    freight_hazard_class = fields.Char(string="Hazard Class", compute='_compute_freight_dg', store=True, readonly=False)
    freight_subsidiary_risk_class = fields.Char(
        string="Subsidiary Risk", compute='_compute_freight_dg', store=True, readonly=False)
    freight_packing_group = fields.Selection(
        DG_PACKING_GROUPS, string="Packing Group", compute='_compute_freight_dg', store=True, readonly=False)
    freight_flash_point = fields.Float(
        string="Flash Point (°C)", digits=(6, 1), compute='_compute_freight_dg', store=True, readonly=False)
    freight_is_limited_quantity = fields.Boolean(
        string="Limited Quantity", compute='_compute_freight_dg', store=True, readonly=False)
    freight_is_excepted_quantity = fields.Boolean(
        string="Excepted Quantity", compute='_compute_freight_dg', store=True, readonly=False)
    freight_sds_attachment = fields.Binary(
        string="Safety Data Sheet", attachment=True, compute='_compute_freight_dg', store=True, readonly=False)
    freight_sds_filename = fields.Char(
        string="SDS File Name", compute='_compute_freight_dg', store=True, readonly=False)
    freight_is_dangerous = fields.Boolean(compute='_compute_freight_is_dangerous', store=True)
    freight_transport_unit = fields.Char(
        string="Transport Unit", copy=False,
        help="The container, trailer or wagon this line is loaded in. Dangerous lines that must be kept apart "
             "may travel in the same shipment when they are in different units.")

    @api.depends('freight_commodity_id')
    def _compute_freight_dg(self):
        """A cargo line starts from its commodity; only a change of commodity starts it over."""
        for move in self:
            commodity = move.freight_commodity_id
            dg = bool(commodity) and commodity.is_hazardous
            move.freight_cargo_type = ('dangerous' if dg else 'normal') if commodity else False
            move.freight_un_number = commodity.un_number if dg else False
            move.freight_proper_shipping_name = commodity.proper_shipping_name if dg else False
            move.freight_hazard_class = commodity.hazard_class if dg else False
            move.freight_subsidiary_risk_class = commodity.subsidiary_risk_class if dg else False
            move.freight_packing_group = commodity.packing_group if dg else False
            move.freight_flash_point = commodity.flash_point if dg else 0.0
            move.freight_is_limited_quantity = commodity.is_limited_quantity if dg else False
            move.freight_is_excepted_quantity = commodity.is_excepted_quantity if dg else False
            move.freight_sds_attachment = commodity.sds_attachment if dg else False
            move.freight_sds_filename = commodity.sds_filename if dg else False

    @api.depends('freight_cargo_type')
    def _compute_freight_is_dangerous(self):
        for move in self:
            move.freight_is_dangerous = move.freight_cargo_type == 'dangerous'

    @api.onchange('freight_cargo_type')
    def _onchange_freight_cargo_type(self):
        """Marking a line dangerous brings the commodity's details; marking it normal drops the details."""
        for move in self:
            commodity = move.freight_commodity_id
            if move.freight_cargo_type == 'dangerous':
                move.freight_un_number = move.freight_un_number or commodity.un_number
                move.freight_proper_shipping_name = move.freight_proper_shipping_name or commodity.proper_shipping_name
                move.freight_hazard_class = move.freight_hazard_class or commodity.hazard_class
            elif move.freight_cargo_type == 'normal':
                move.freight_un_number = move.freight_proper_shipping_name = move.freight_hazard_class = False
                move.freight_subsidiary_risk_class = move.freight_packing_group = False
                move.freight_is_limited_quantity = move.freight_is_excepted_quantity = False

    def _freight_dg_missing(self):
        """Names of the required classification details a dangerous line still lacks."""
        self.ensure_one()
        if self.freight_cargo_type != 'dangerous':
            return []
        labels = dg_field_labels(self.env)
        return [label for name, label in labels.items() if not self[name]]

    def _freight_dg_label(self):
        self.ensure_one()
        return " ".join(filter(None, [self.freight_un_number, self.freight_proper_shipping_name
                                      or self.product_id.display_name]))

    @api.constrains('freight_cargo_type', 'freight_un_number', 'freight_proper_shipping_name', 'freight_hazard_class')
    def _check_freight_dg(self):
        """A dangerous cargo line needs its classification. Old lines are only flagged when the shipment moves."""
        if self.env.context.get('freight_dg_skip_check'):
            return
        for move in self:
            if not move.picking_id.is_freight or move.freight_cargo_type != 'dangerous':
                continue
            if move.freight_un_number and not is_valid_un_number(move.freight_un_number):
                raise ValidationError(_("%(line)s: the UN number must be four digits, for example UN1263.",
                                        line=move.product_id.display_name))
            missing = move._freight_dg_missing()
            if missing:
                raise ValidationError(_("%(line)s is dangerous goods: enter the %(missing)s.",
                                        line=move.product_id.display_name, missing=", ".join(missing)))

    def _freight_check_dg_rights(self, vals_list):
        """Relabelling hazardous cargo as normal is a classification change: only a DG manager does it."""
        if can_maintain_dg(self.env):
            return
        for vals in vals_list:
            if vals.get('freight_cargo_type') == 'normal':
                commodity = self.env['freight.commodity'].browse(vals.get('freight_commodity_id')) \
                    if vals.get('freight_commodity_id') else self.env['freight.commodity']
                if commodity.is_hazardous:
                    raise AccessError(_("Only a Document Verifier can mark a dangerous commodity as normal cargo."))

    def _freight_check_dg_after_confirmation(self, vals):
        """Once the customer confirmed the order, only a Document Verifier may declare the cargo dangerous."""
        if self.env.su or self.env.user.has_group(DG_MANAGER_GROUP) or vals.get('freight_cargo_type') != 'dangerous':
            return
        if any(move.picking_id.is_freight and move.picking_id.freight_sale_state == 'sale'
               and move.freight_cargo_type != 'dangerous' for move in self):
            raise AccessError(_("The order is confirmed: only a Document Verifier can mark this cargo as dangerous goods."))

    @api.depends('product_id')
    def _compute_freight_commodity(self):
        commodities = self.env['freight.commodity'].with_context(active_test=False).search(
            [('product_id', 'in', self.product_id.ids)])
        by_product = {c.product_id.id: c for c in commodities}
        for move in self:
            # a line the user is editing keeps its commodity until the product changes
            move.freight_commodity_id = by_product.get(move.product_id.id, move.freight_commodity_id)

    def _inverse_freight_commodity(self):
        for move in self:
            if move.freight_commodity_id.product_id and move.product_id != move.freight_commodity_id.product_id:
                move.product_id = move.freight_commodity_id.product_id

    @api.onchange('freight_commodity_id')
    def _onchange_freight_commodity_id(self):
        if self.freight_commodity_id.product_id:
            self.product_id = self.freight_commodity_id.product_id

    def _freight_auto_figures(self):
        return self.product_id.weight * self.product_uom_qty, self.product_id.volume * self.product_uom_qty

    def _freight_differs_from_auto(self):
        weight, volume = self._freight_auto_figures()
        return bool(
            float_compare(self.freight_weight, weight, precision_digits=3)
            or float_compare(self.freight_volume, volume, precision_digits=3),
        )

    @api.depends()
    def _compute_freight_measured(self):
        # set once (on create / when the column is added): figures that differ from the commodity were measured
        for move in self:
            move.freight_measured = move._freight_differs_from_auto()

    @api.depends('product_id', 'product_uom_qty', 'freight_measured')
    def _compute_freight_weight(self):
        for move in self:
            if not move.freight_measured:
                move.freight_weight = move._freight_auto_figures()[0]

    @api.depends('product_id', 'product_uom_qty', 'freight_measured')
    def _compute_freight_volume(self):
        for move in self:
            if not move.freight_measured:
                move.freight_volume = move._freight_auto_figures()[1]

    @api.onchange('product_id')
    def _onchange_freight_commodity(self):
        # a new commodity starts again from its own weight and volume
        self.freight_measured = False

    @api.onchange('freight_weight', 'freight_volume')
    def _onchange_freight_figures(self):
        # typing figures that differ from commodity x quantity marks the line as measured
        if self._freight_differs_from_auto():
            self.freight_measured = True

    @api.constrains('freight_weight', 'freight_volume', 'product_uom_qty')
    def _check_freight_figures(self):
        """Reject zero/negative quantity and negative weight or volume on freight lines."""
        for move in self:
            if not move.picking_id.is_freight:
                continue
            if move.product_uom_qty <= 0:
                raise ValidationError(_("Cargo quantity must be greater than zero."))
            if move.freight_weight < 0 or move.freight_volume < 0:
                raise ValidationError(_("Cargo weight and volume cannot be negative."))

    @api.model_create_multi
    def create(self, vals_list):
        """Check the dangerous goods rights and normalise the UN number of cargo lines."""
        self._freight_check_dg_rights(vals_list)
        for vals in vals_list:
            if vals.get('freight_un_number'):
                vals['freight_un_number'] = normalize_un_number(vals['freight_un_number'])
        moves = super().create(vals_list)
        moves._freight_sync_parent_lead()
        moves.picking_id._freight_resync_docs()  # dangerous cargo adds papers to the list
        return moves

    def _freight_delivered_qty(self):
        """The quantity delivered to the consignee when the shipment is delivered: what was ordered."""
        self.ensure_one()
        return self.product_uom_qty

    def write(self, vals):
        """Check the dangerous goods rights when a cargo line changes its cargo type."""
        self._freight_check_dg_after_confirmation(vals)
        if vals.get('freight_cargo_type') == 'normal':
            for move in self.filtered('freight_commodity_id'):
                move._freight_check_dg_rights([dict(vals, freight_commodity_id=move.freight_commodity_id.id)])
        if vals.get('freight_un_number'):
            vals = dict(vals, freight_un_number=normalize_un_number(vals['freight_un_number']))
        res = super().write(vals)
        cargo_fields = {'product_id', 'freight_commodity_id', 'product_uom_qty',
                        'freight_package_type_id', 'freight_weight', 'freight_volume', 'state',
                        'freight_cargo_type'}
        if cargo_fields & vals.keys():
            self._freight_sync_parent_lead()
            self.picking_id._freight_resync_docs()
        return res

    def unlink(self):
        """Sync remaining cargo back to the linked lead after deleting lines."""
        pickings = self.mapped('picking_id').filtered(lambda p: p.is_freight and p.freight_lead_id)
        all_pickings = self.picking_id
        res = super().unlink()
        if pickings:
            pickings._freight_sync_to_lead(sync_cargo=True)
        all_pickings.exists()._freight_resync_docs()
        return res

    def _freight_sync_parent_lead(self):
        """Push cargo summary updates to linked leads."""
        pickings = self.mapped('picking_id').filtered(lambda p: p.is_freight and p.freight_lead_id)
        if pickings:
            pickings._freight_sync_to_lead(sync_cargo=True)
