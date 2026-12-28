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
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestTextilePurchase(TransactionCase):
    """Test textile material purchase defaults, constraints, and workflow."""

    @classmethod
    def setUpClass(cls):
        """Prepare partners, UoM, material, and non-material products."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)],
            limit=1,
        )
        cls.supplier = cls.env['res.partner'].create({
            'name': 'Arvind Yarn Mills',
            'is_vendors': True,
        })
        cls.non_supplier = cls.env['res.partner'].create({
            'name': 'Metro Garment Buyer',
            'is_customer': True,
            'is_vendors': False,
        })
        cls.broker = cls.env['res.partner'].create({
            'name': 'Shree Textile Brokers',
            'is_broker': True,
        })
        cls.transporter = cls.env['res.partner'].create({
            'name': 'FastFreight Logistics',
            'is_transporter': True,
        })
        cls.kg_uom = cls.env.ref('uom.product_uom_kgm')
        cls.yarn_material = cls.env['product.template'].create({
            'name': '40s Combed Cotton Yarn',
            'is_material': True,
            'material_type': 'yarn',
            'uom_id': cls.kg_uom.id,
        }).product_variant_id
        cls.finished_product = cls.env['product.template'].create({
            'name': 'Men Polo Shirt',
            'is_material': False,
            'type': 'consu',
            'is_storable': True,
            'purchase_ok': True,
        }).product_variant_id

    def test_01_material_defaults(self):
        """Material products default to storable and purchasable."""
        self.assertTrue(self.yarn_material.is_storable)
        self.assertTrue(self.yarn_material.purchase_ok)

    def test_02_material_po_constraints(self):
        """Material POs reject non-suppliers and non-material products."""
        po_bad_vendor = self.env['purchase.order'].create({
            'partner_id': self.non_supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 10.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 250.0,
            })],
        })
        with self.assertRaises(UserError):
            po_bad_vendor.button_confirm()

        po_bad_product = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.finished_product.id,
                'product_qty': 5.0,
                'price_unit': 500.0,
            })],
        })
        with self.assertRaises(UserError):
            po_bad_product.button_confirm()

    def test_03_independent_purchase_flow_to_stock(self):
        """Confirming and receiving updates stock and transporter."""
        po = self.env['purchase.order'].with_context(default_is_material_po=True).create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'broker_id': self.broker.id,
            'transporter_id': self.transporter.id,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 60.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 220.0,
                'shade_lot_ref': 'LOT-IND-01',
            })],
        })
        po.button_confirm()
        self.assertEqual(po.state, 'purchase')
        self.assertEqual(len(po.picking_ids), 1)

        receipt = po.picking_ids
        self.assertEqual(receipt.transporter_id, self.transporter)
        receipt.move_ids.quantity = 60.0
        receipt.move_ids.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(po.order_line.qty_received, 60.0)

        if 'textile.material.qc' not in self.env:
            self.assertEqual(receipt.location_dest_id, self.warehouse.lot_stock_id)
            self.assertEqual(
                self.env['stock.quant']._get_available_quantity(
                    self.yarn_material,
                    self.warehouse.lot_stock_id,
                ),
                60.0,
            )

    def test_04_optional_manager_approval(self):
        """Two-step approval routes material POs through purchase manager."""
        buyer = self.env['res.users'].create({
            'name': 'Textile Buyer',
            'login': 'textile_buyer_ind_test',
            'email': 'buyer_ind@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_user').id,
                self.env.ref('stock.group_stock_user').id,
            ])],
        })
        manager = self.env['res.users'].create({
            'name': 'Textile Purchase Manager',
            'login': 'textile_manager_ind_test',
            'email': 'manager_ind@example.com',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_manager').id,
                self.env.ref('stock.group_stock_user').id,
            ])],
        })
        self.company.write({
            'po_double_validation': 'two_step',
            'po_double_validation_amount': 1000.0,
        })

        po = self.env['purchase.order'].with_user(buyer).create({
            'partner_id': self.supplier.id,
            'is_material_po': True,
            'order_line': [Command.create({
                'product_id': self.yarn_material.id,
                'product_qty': 25.0,
                'uom_id': self.kg_uom.id,
                'price_unit': 200.0,
            })],
        })
        po.button_confirm()
        self.assertEqual(po.state, 'to approve')

        po.with_user(manager).button_approve()
        self.assertEqual(po.state, 'purchase')
