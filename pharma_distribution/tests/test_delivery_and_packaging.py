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
from datetime import datetime
from dateutil.relativedelta import relativedelta
from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDeliveryAndPackaging(TransactionCase):
    """Test suite for storage-condition delivery splitting, default Put in Pack,
    package storage temperature fields, CoA delivery actions, and helper methods.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        cls.dummy_file = b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'

        cls.customer_rec = cls.env['customer'].create({
            'name': 'Delivery Split Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'delivery_split@example.com',
            'pharmacy_license_no': 'DL-SPLIT-001',
            'pharmacy_license_file': cls.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=365),
            'pharmacist_name': 'Dr. Split',
            'pharmacist_reg_no': 'REG-SPLIT-001',
            'pharmacist_cert_file': cls.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=365),
        })
        cls.customer_rec.action_send_request()
        cls.customer_rec.action_receive_documents()
        cls.customer_rec.action_approve()
        cls.partner = cls.customer_rec.partner_id

        cls.cat_ambient = cls.env.ref('pharma_distribution.storage_category_ambient')
        cls.cat_cool = cls.env.ref('pharma_distribution.storage_category_controlled_cool')
        cls.cat_cold = cls.env.ref('pharma_distribution.storage_category_cold')
        cls.cat_frozen = cls.env.ref('pharma_distribution.storage_category_frozen')

        cls.prod_cold_a = cls.env['product.product'].create({
            'name': 'Vaccine Alpha (2-8C)',
            'is_storable': True,
            'storage_category_id': cls.cat_cold.id,
        })
        cls.prod_cold_b = cls.env['product.product'].create({
            'name': 'Vaccine Beta (2-8C)',
            'is_storable': True,
            'storage_category_id': cls.cat_cold.id,
        })
        cls.prod_frozen = cls.env['product.product'].create({
            'name': 'Biologic Frozen (-25 to -15C)',
            'is_storable': True,
            'storage_category_id': cls.cat_frozen.id,
        })
        cls.prod_cool = cls.env['product.product'].create({
            'name': 'Tablet Controlled Cool (8-15C)',
            'is_storable': True,
            'storage_category_id': cls.cat_cool.id,
        })
        cls.prod_ambient_a = cls.env['product.product'].create({
            'name': 'Syrup Ambient A',
            'is_storable': True,
            'storage_category_id': cls.cat_ambient.id,
        })
        cls.prod_ambient_b = cls.env['product.product'].create({
            'name': 'Syrup Ambient B',
            'is_storable': True,
            'is_storage': False,
        })

    def test_01_delivery_split_by_storage_condition(self):
        """Products split by storage class / package storage condition (max 4 deliveries)."""
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {'product_id': self.prod_cold_a.id, 'product_uom_qty': 2}),
                (0, 0, {'product_id': self.prod_frozen.id, 'product_uom_qty': 1}),
                (0, 0, {'product_id': self.prod_cold_b.id, 'product_uom_qty': 3}),
                (0, 0, {'product_id': self.prod_cool.id, 'product_uom_qty': 4}),
                (0, 0, {'product_id': self.prod_ambient_a.id, 'product_uom_qty': 5}),
                (0, 0, {'product_id': self.prod_ambient_b.id, 'product_uom_qty': 6}),
            ],
        })
        so.action_confirm()

        import re
        pickings = so.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        self.assertEqual(len(pickings), 4)
        so_match = re.search(r'(\d+)$', so.name or '')
        expected_suffix = f"/{int(so_match.group(1)):03d}" if so_match else f"/{so.name}"
        self.assertTrue(all(p.name.endswith(expected_suffix) for p in pickings))

        by_key = {p.storage_condition_key: p for p in pickings}
        self.assertIn('ambient', by_key)
        self.assertEqual(
            by_key['ambient'].move_ids.mapped('product_id'),
            self.prod_ambient_a | self.prod_ambient_b,
        )

    def test_02_put_in_pack_default_flow(self):
        """Odoo's default Put in Pack flow works without temperature compatibility blocks."""
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        stock_loc = warehouse.lot_stock_id
        self.env['stock.quant']._update_available_quantity(self.prod_cold_a, stock_loc, 10.0)
        self.env['stock.quant']._update_available_quantity(self.prod_ambient_a, stock_loc, 10.0)

        picking = self.env['stock.picking'].create({
            'partner_id': self.partner.id,
            'picking_type_id': warehouse.out_type_id.id,
            'location_id': stock_loc.id,
            'location_dest_id': self.partner.property_stock_customer.id,
            'move_ids': [
                (0, 0, {
                    'product_id': self.prod_cold_a.id,
                    'product_uom_qty': 2.0,
                    'product_uom': self.prod_cold_a.uom_id.id,
                    'location_id': stock_loc.id,
                    'location_dest_id': self.partner.property_stock_customer.id,
                }),
                (0, 0, {
                    'product_id': self.prod_ambient_a.id,
                    'product_uom_qty': 2.0,
                    'product_uom': self.prod_ambient_a.uom_id.id,
                    'location_id': stock_loc.id,
                    'location_dest_id': self.partner.property_stock_customer.id,
                }),
            ],
        })
        picking.action_confirm()
        picking.action_assign()
        for ml in picking.move_line_ids:
            ml.quantity = ml.move_id.product_uom_qty

        package = picking.move_line_ids.action_put_in_pack()
        self.assertTrue(package)
        self.assertTrue(all(ml.result_package_id for ml in picking.move_line_ids))

    def test_03_package_and_package_type_storage_temperature(self):
        """Test storage temperature fields, inheritance, and range validation on packages and package types."""
        pack_type = self.env['stock.package.type'].create({
            'name': 'Insulated Cold Box 2-8C',
            'is_storage': True,
            'min_temperature': 2.0,
            'max_temperature': 8.0,
        })
        self.assertEqual(pack_type.storage_condition_display, 'Store 2–8°C')

        with self.assertRaises(ValidationError):
            pack_type.write({'min_temperature': 12.0, 'max_temperature': 4.0})

        package = self.env['stock.package'].create({
            'name': 'PKG-TEST-001',
            'package_type_id': pack_type.id,
        })
        self.assertTrue(package.is_storage)
        self.assertEqual(package.min_temperature, 2.0)
        self.assertEqual(package.max_temperature, 8.0)
        self.assertEqual(package.storage_condition_display, 'Store 2–8°C')

        with self.assertRaises(ValidationError):
            package.write({'min_temperature': 15.0, 'max_temperature': 5.0})

        package_new = self.env['stock.package'].new({'package_type_id': pack_type.id})
        package_new._onchange_package_type_id_storage()
        self.assertTrue(package_new.is_storage)
        self.assertEqual(package_new.min_temperature, 2.0)
        self.assertEqual(package_new.max_temperature, 8.0)

    def test_04_delivery_and_sale_order_coa_actions(self):
        """Test batch CoA computation, auto-generation, viewing, and PDF report actions."""
        tracked_prod = self.env['product.product'].create({
            'name': 'Tracked CoA Product',
            'is_storable': True,
            'tracking': 'lot',
        })
        lot = self.env['stock.lot'].create({
            'name': 'LOT-COA-001',
            'product_id': tracked_prod.id,
            'manufacture_date': fields.Date.today() - relativedelta(days=10),
            'expiration_date': datetime.now() + relativedelta(days=180),
        })
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(tracked_prod, warehouse.lot_stock_id, 10.0, lot_id=lot)

        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {'product_id': tracked_prod.id, 'product_uom_qty': 2.0}),
            ],
        })
        so.action_confirm()
        picking = so.picking_ids[0]

        # Clear any auto-assigned lots to verify empty-lot error handling
        picking.move_line_ids.write({'lot_id': False})
        self.assertEqual(picking.coa_count, 0)
        self.assertEqual(so.coa_count, 0)
        with self.assertRaises(UserError):
            picking.action_view_batch_coas()
        with self.assertRaises(UserError):
            picking.action_download_delivery_coas()
        with self.assertRaises(UserError):
            so.action_view_delivery_coas()

        # Assign lot and verify CoA generation & actions
        if picking.move_line_ids:
            picking.move_line_ids.write({'lot_id': lot.id})
        else:
            self.env['stock.move.line'].create({
                'move_id': picking.move_ids[:1].id,
                'picking_id': picking.id,
                'product_id': tracked_prod.id,
                'product_uom_id': tracked_prod.uom_id.id,
                'lot_id': lot.id,
                'quantity': 2.0,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': picking.location_dest_id.id,
                'company_id': self.env.company.id,
            })
        picking.invalidate_recordset()
        picking._compute_coa_records()
        so._compute_delivery_coa_count()
        self.assertEqual(picking.coa_count, 1)
        self.assertEqual(so.coa_count, 1)

        view_action = picking.action_view_batch_coas()
        self.assertEqual(view_action['res_model'], 'pharma.coa')
        so_action = so.action_view_delivery_coas()
        self.assertEqual(so_action['res_model'], 'pharma.coa')

        # With a document layout set, Odoo prints at once instead of asking for one.
        self.env.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        dl_action = picking.action_download_delivery_coas()
        self.assertEqual(dl_action['type'], 'ir.actions.report')

        coa = picking._get_or_create_lot_coa(lot)
        self.assertTrue(coa)
        coa_pdf_action = coa.action_download_coa_pdf()
        self.assertEqual(coa_pdf_action['type'], 'ir.actions.report')

    def test_05_partner_license_scope_and_customer_helpers(self):
        """Test partner customer count/view action, license scope product count, and customer helpers."""
        self.partner._compute_pharma_customer_count()
        self.assertGreaterEqual(self.partner.pharma_customer_count, 1)
        partner_action = self.partner.action_view_pharma_customer()
        self.assertEqual(partner_action['res_model'], 'customer')

        scope = self.env['pharma.license.scope'].create({
            'name': 'Test Scope Count',
            'code': 'test_scope_count',
        })
        self.env['product.template'].create({
            'name': 'Scoped Product',
            'license_scope_id': scope.id,
        })
        scope._compute_product_count()
        self.assertEqual(scope.product_count, 1)

        self.customer_rec.action_send_expiry_warning()
        self.assertEqual(self.customer_rec.last_expiry_warning_sent_date, fields.Date.today())

        no_email_customer = self.env['customer'].create({
            'name': 'No Email Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'temp_noemail@example.com',
        })
        no_email_customer.write({'email': ''})
        with self.assertRaises(UserError):
            no_email_customer.action_send_expiry_warning()

        renew_view = self.customer_rec.action_view_renewals()
        self.assertEqual(renew_view['res_model'], 'customer')
