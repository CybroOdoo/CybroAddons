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
from odoo import api, models

# 1x1 PNG: the customer's photo of the transport damage.
DEMO_PNG = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkY'
            'AAAAAYAAjCB0C8AAAAASUVORK5CYII=')
DIST = 'pharma_distribution.'


class PharmaReturnsDemo(models.AbstractModel):
    """Builds the demo returns, complaints and recall on a delivered shipment."""
    _name = 'pharma.returns.demo'
    _description = 'Returns & Recall Demo Data Loader'

    @api.model
    def _load_demo_returns(self):
        """Invoice the orders of the delivered Harbor shipment, then return,
        complain about and recall part of what it delivered, as the
        administrator, with the same buttons a user clicks."""
        ref = self.env.ref
        shipment = ref('pharma_dispatch.demo_shipment_harbor', raise_if_not_found=False)
        if not shipment or shipment.state != 'delivered' \
                or ref('pharma_returns_recall.demo_return_harbor_paracetamol', raise_if_not_found=False):
            return
        env = self.with_user(ref('base.user_admin')).with_context(skip_sms=True).env
        demo = self.with_env(env)
        shipment = shipment.with_env(env)
        pickings = shipment.delivery_ids.picking_id

        invoices = pickings.sale_id._create_invoices()
        invoices.action_post()

        # 20 Paracetamol tablets come back: their cartons arrived wet.
        picking, lot = demo._delivered(pickings, DIST + 'demo_so_harbor_ambient',
                                       DIST + 'demo_product_paracetamol', 20)
        sales_return = demo._return(
            picking, lot, 20, 'damaged',
            'Two outer cartons arrived wet (rain at unloading); the strips are '
            'intact but the cartons cannot be sold.')

        # Transport damage: crushed Amoxicillin blisters, photo received.
        picking, lot = demo._delivered(pickings, DIST + 'demo_so_harbor_ambient',
                                       DIST + 'demo_product_amoxicillin', 10)
        Complaint = env['pharma.complaint']
        transport = Complaint.create({
            'partner_id': picking.partner_id.id,
            'product_id': lot.product_id.id,
            'picking_id': picking.id,
            'lot_id': lot.id,
            'source': 'phone',
            'classification': 'major',
            'description': 'One carton of Amoxicillin 500 mg Capsules was crushed '
                           'in the truck: 10 blister strips are broken.',
        })
        transport.action_investigate()

        # Customer-specific: loose dropper tips on the eye drops.
        picking, lot = demo._delivered(pickings, DIST + 'demo_so_harbor_all4_a',
                                       DIST + 'demo_product_chloramphenicol', 1)
        other = Complaint.create({
            'partner_id': picking.partner_id.id,
            'product_id': lot.product_id.id,
            'picking_id': picking.id,
            'lot_id': lot.id,
            'source': 'email',
            'classification': 'minor',
            'description': 'The pharmacist reports that the dropper tips of several '
                           'Chloramphenicol eye drop bottles came loose when opened.',
        })

        self.env['ir.model.data']._update_xmlids([
            {'xml_id': 'pharma_returns_recall.demo_return_harbor_paracetamol',
             'record': sales_return, 'noupdate': True},
            {'xml_id': 'pharma_returns_recall.demo_complaint_transport',
             'record': transport, 'noupdate': True},
            {'xml_id': 'pharma_returns_recall.demo_complaint_other',
             'record': other, 'noupdate': True},
        ])

    def _delivered(self, pickings, order_xmlid, product_xmlid, qty):
        """The delivery of the order that carried the product, and a batch of
        it delivered in at least ``qty`` units."""
        order = self.env.ref(order_xmlid)
        product = self.env.ref(product_xmlid)
        picking = pickings.filtered(
            lambda p: p.sale_id == order and product in p.move_ids.product_id)[:1]
        line = picking.move_line_ids.filtered(
            lambda entry: entry.product_id == product and entry.quantity >= qty)[:1]
        return picking, line.lot_id

    def _return(self, picking, lot, qty, return_type, reason):
        """Return ``qty`` of the batch with the delivery's Return button and
        validate it: it lands in Returns Quarantine with a deviation and a
        credit note."""
        sales_return = picking._create_return()
        sales_return.move_ids.filtered(lambda m: m.product_id != lot.product_id).unlink()
        sales_return.write({'pharma_return_type': return_type, 'pharma_return_reason': reason})
        move = sales_return.move_ids
        move.product_uom_qty = qty
        sales_return.action_confirm()
        move.move_line_ids.unlink()
        self.env['stock.move.line'].create({
            'move_id': move.id, 'picking_id': sales_return.id,
            'product_id': lot.product_id.id, 'product_uom_id': move.product_uom.id,
            'lot_id': lot.id, 'quantity': qty, 'picked': True,
            'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
        })
        sales_return.button_validate()
        return sales_return
