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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class PurchaseOrder(models.Model):
    """Extend purchase orders for material procurement and logistics."""

    _inherit = 'purchase.order'

    is_material_po = fields.Boolean(
        string='Material Purchase',
        default=lambda self: bool(self.env.context.get('default_is_material_po')),
        copy=True,
        tracking=True,
        help='If enabled, restricts vendors to suppliers and products to textile materials.',
    )
    broker_id = fields.Many2one(
        'res.partner',
        domain="[('is_broker', '=', True)]",
        check_company=True,
        tracking=True,
    )
    agent_id = fields.Many2one(
        'res.partner',
        domain="[('is_agent', '=', True)]",
        check_company=True,
        tracking=True,
    )
    transporter_id = fields.Many2one(
        'res.partner',
        domain="[('is_transporter', '=', True)]",
        check_company=True,
        tracking=True,
    )

    def _get_product_catalog_domain(self):
        """Restrict catalog domain to materials on material purchase orders."""
        domain = super()._get_product_catalog_domain()
        if self.is_material_po:
            domain &= Domain('is_material', '=', True)
        return domain

    def _validate_material_po_constraints(self):
        """Ensure material POs use supplier vendors and material products."""
        for order in self.filtered('is_material_po'):
            if order.partner_id and not order.partner_id.is_vendors:
                raise UserError(self.env._(
                    'Vendor "%(vendor)s" is not marked as a Supplier (Is Supplier) '
                    'in Textile Management > Purchase > Vendors.',
                    vendor=order.partner_id.display_name,
                ))
            non_materials = order.order_line.filtered(
                lambda line: (
                    not line.display_type
                    and not line.is_downpayment
                    and line.product_id
                    and not line.product_id.is_material
                ),
            )
            if non_materials:
                raise UserError(self.env._(
                    'Only products marked as Material can be purchased on Material Purchase Order '
                    '%(order)s (found: %(products)s).',
                    order=order.name,
                    products=', '.join(non_materials.mapped('product_id.display_name')),
                ))

    def button_confirm(self):
        """Validate material order constraints before confirming."""
        self._validate_material_po_constraints()
        return super().button_confirm()

    def _create_picking(self):
        """Propagate the order transporter onto newly created receipts."""
        res = super()._create_picking()
        for order in self.filtered(lambda po: po.is_material_po and po.transporter_id):
            open_pickings = order.picking_ids.filtered(
                lambda p: p.state not in ('done', 'cancel') and not p.transporter_id,
            )
            if open_pickings:
                open_pickings.write({'transporter_id': order.transporter_id.id})
        return res

    @api.model
    def _ensure_demo_material_po(self, xml_id, po_vals, confirm=False):
        """Create or recover a demo Material PO without altering done moves."""
        po = self.env.ref(xml_id, raise_if_not_found=False)
        if po and po._name == 'purchase.order':
            if not po.is_material_po:
                po.is_material_po = True
            if confirm:
                if po.state == 'draft' and po.picking_ids:
                    po.write({'state': 'purchase'})
                elif po.state == 'draft':
                    po.button_confirm()
            return po, False

        po = self.create(po_vals)
        self.env['ir.model.data'].sudo()._update_xmlids([{
            'xml_id': xml_id,
            'record': po,
            'noupdate': True,
        }])
        if confirm:
            po.button_confirm()
        return po, True

    @api.model
    def _load_textile_purchase_demo(self):
        """Idempotently load demo RFQs and POs for Textile Purchase."""
        today = fields.Datetime.now()
        yarn = self.env.ref('textile_base.demo_material_yarn').product_variant_id
        poplin = self.env.ref('textile_base.demo_material_poplin').product_variant_id
        greige = self.env.ref('textile_base.demo_material_greige').product_variant_id
        dye = self.env.ref('textile_base.demo_material_dye').product_variant_id
        kg_uom = self.env.ref('uom.product_uom_kgm')
        meter_uom = self.env.ref('uom.product_uom_meter')
        admin = self.env.ref('base.user_admin')

        self._ensure_demo_material_po(
            'textile_base.demo_po_draft_rfq',
            {
                'partner_id': self.env.ref('textile_base.demo_partner_supplier_kaveri').id,
                'is_material_po': True,
                'broker_id': self.env.ref('textile_base.demo_partner_broker_laxmi').id,
                'transporter_id': self.env.ref('textile_base.demo_partner_transporter_bluestar').id,
                'user_id': admin.id,
                'order_line': [
                    Command.create({
                        'product_id': yarn.id,
                        'product_qty': 150.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 240.0,
                        'shade_lot_ref': 'RAW-ECRU-01',
                        'date_planned': today + relativedelta(days=5),
                    }),
                    Command.create({
                        'product_id': poplin.id,
                        'product_qty': 200.0,
                        'uom_id': meter_uom.id,
                        'price_unit': 145.0,
                        'shade_lot_ref': 'NAVY-SHADE-04',
                        'date_planned': today + relativedelta(days=5),
                    }),
                ],
            },
            confirm=False,
        )

        self._ensure_demo_material_po(
            'textile_base.demo_po_ready_receipt',
            {
                'partner_id': self.env.ref('textile_base.demo_partner_supplier_lotus').id,
                'is_material_po': True,
                'agent_id': self.env.ref('textile_base.demo_partner_agent_deccan').id,
                'transporter_id': self.env.ref('textile_base.demo_partner_transporter_bluestar').id,
                'user_id': admin.id,
                'order_line': [
                    Command.create({
                        'product_id': greige.id,
                        'product_qty': 100.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 310.0,
                        'shade_lot_ref': 'GREIGE-KNIT-22',
                        'date_planned': today + relativedelta(days=2),
                    }),
                    Command.create({
                        'product_id': dye.id,
                        'product_qty': 50.0,
                        'uom_id': kg_uom.id,
                        'price_unit': 520.0,
                        'shade_lot_ref': 'RB-BATCH-09',
                        'date_planned': today + relativedelta(days=2),
                    }),
                ],
            },
            confirm=True,
        )
