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
from datetime import date, timedelta
from odoo.tests import common


class PharmaReturnsRecallCommon(common.TransactionCase):
    """Shared fixtures for pharma_returns_recall unit tests."""

    @classmethod
    def setUpClass(cls):
        """Set up shared warehouse, locations, users, products, and lots."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.customer_location = cls.env.ref('stock.stock_location_customers')
        cls.supplier_location = cls.env.ref('stock.stock_location_suppliers')
        cls.outgoing_type = cls.warehouse.out_type_id
        cls.incoming_type = cls.warehouse.in_type_id
        cls.internal_type = cls.warehouse.int_type_id

        cls.quarantine_location = cls.env['stock.location'].create({
            'name': 'Test Returns Quarantine',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'company_id': cls.company.id,
        })
        cls.retention_location = cls.env['stock.location'].create({
            'name': 'Test Retention Storage',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'company_id': cls.company.id,
        })
        cls.company.pharma_returns_quarantine_location_id = cls.quarantine_location

        qa_group = cls.env.ref('pharmaceutical_base.group_pharma_role_qa')
        user_group = cls.env.ref('pharmaceutical_base.group_pharma_role_user')
        base_group = cls.env.ref('base.group_user')
        stock_user_group = cls.env.ref('stock.group_stock_user')

        cls.qa_user = cls.env['res.users'].create({
            'name': 'Pharma QA Test User',
            'login': 'pharma_qa_test_user',
            'email': 'qa_test@example.com',
            'group_ids': [(6, 0, [base_group.id, stock_user_group.id, qa_group.id])],
        })
        cls.role_user = cls.env['res.users'].create({
            'name': 'Pharma Role Test User',
            'login': 'pharma_role_test_user',
            'email': 'role_test@example.com',
            'group_ids': [(6, 0, [base_group.id, stock_user_group.id, user_group.id])],
        })

        cls.customer = cls.env['res.partner'].create({
            'name': 'Test Pharmacy Customer',
            'email': 'customer@example.com',
        })
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Test Pharma Vendor',
            'email': 'vendor@example.com',
        })

        cls.tablet_tmpl = cls.env['product.template'].create({
            'name': 'Test Paracetamol 500mg',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
        })
        cls.tablet = cls.tablet_tmpl.product_variant_id

        cls.released_lot = cls.env['stock.lot'].create({
            'name': 'LOT-REL-001',
            'product_id': cls.tablet.id,
            'company_id': cls.company.id,
            'lot_status': 'released',
            'expiry_date': date.today() + timedelta(days=365),
        })
        cls.near_expiry_lot = cls.env['stock.lot'].create({
            'name': 'LOT-NEAR-001',
            'product_id': cls.tablet.id,
            'company_id': cls.company.id,
            'lot_status': 'released',
            'expiry_date': date.today() + timedelta(days=15),
        })

    def create_outgoing_delivery(self, product, lot, qty=10.0, partner=None, location=None):
        """Create and validate a done outgoing delivery picking for a lot."""
        partner = partner or self.customer
        location = location or self.stock_location
        self.env['stock.quant']._update_available_quantity(
            product, location, qty, lot_id=lot
        )
        picking = self.env['stock.picking'].create({
            'partner_id': partner.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': location.id,
                'location_dest_id': self.customer_location.id,
            })],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': product.id,
                'product_uom_id': product.uom_id.id,
                'lot_id': lot.id,
                'quantity': qty,
                'picked': True,
                'location_id': location.id,
                'location_dest_id': self.customer_location.id,
            })
            move.picked = True
        picking._action_done()
        return picking

    def recover(self, recall, qty=None, recovered=None):
        """Move recall to recovery, acknowledge customers, and set recovered quantities."""
        if recall.state == 'initiated':
            if recall.customer_ids:
                recall.with_user(self.qa_user).action_send_notifications()
            recall.with_user(self.qa_user).action_start_recovery()
        for line in recall.customer_ids:
            if recovered and line in recovered:
                line.recovered_qty = recovered[line]
            elif qty is not None:
                line.recovered_qty = qty
            if line.recall_id.recover_stock and line.unaccounted_qty > 0 and not line.unaccounted_explanation:
                line.unaccounted_explanation = 'Unaccounted stock noted in test'
            if line.acknowledgement_status == 'pending':
                line.action_mark_acknowledged()

    def close_deviation(self, deviation, disposition):
        """Close a pharma.deviation with the given disposition ('release' or 'reject')."""
        if deviation.status != 'under_investigation':
            deviation.with_user(self.qa_user).action_investigate()
        for capa in deviation.capa_ids.filtered(lambda c: c.status != 'closed'):
            capa.sudo().write({'status': 'closed'})
        deviation.with_user(self.qa_user).write({
            'disposition': disposition,
            'root_cause': 'Test root cause',
        })
        deviation.with_user(self.qa_user).action_close()

