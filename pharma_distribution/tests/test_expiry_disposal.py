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
from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestExpiryDisposal(TransactionCase):
    """Test suite for expired product ribbon and automated movement to disposal location."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        if not cls.warehouse:
            cls.warehouse = cls.env['stock.warehouse'].create({
                'name': 'Test Pharma Warehouse',
                'code': 'TPW',
                'company_id': cls.env.company.id,
            })

        cls.product = cls.env['product.product'].create({
            'name': 'Pharma Test Drug Tablets',
            'is_storable': True,
            'tracking': 'lot',
            'use_expiration_date': True,
        })

        cls.stock_loc = cls.warehouse.lot_stock_id

    def test_01_expired_lot_ribbon_and_computation(self):
        """Test is_expired computation for future and past expiration dates."""
        future_date = fields.Datetime.now() + timedelta(days=30)
        lot_active = self.env['stock.lot'].create({
            'name': 'LOT-VALID-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': future_date,
        })
        self.assertFalse(lot_active.is_expired, "Active lot should not be expired.")

        past_date = fields.Datetime.now() - timedelta(days=5)
        lot_expired = self.env['stock.lot'].create({
            'name': 'LOT-EXP-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': past_date,
        })
        self.assertTrue(lot_expired.is_expired, "Lot with past expiration date should be marked as expired.")

    def test_02_auto_move_to_warehouse_disposal_on_expiry(self):
        """Test moving on-hand stock of an expired lot to the warehouse disposal location."""
        # Create lot with future date first
        future_date = fields.Datetime.now() + timedelta(days=60)
        lot = self.env['stock.lot'].create({
            'name': 'LOT-DISPOSE-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': future_date,
        })

        # Add 10 units of stock to main warehouse stock location
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 10.0, lot_id=lot)

        # Verify stock is in main stock location
        quant_stock = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', self.stock_loc.id),
        ])
        self.assertEqual(quant_stock.quantity, 10.0)

        # Now simulate lot expiry (update expiration_date to the past)
        past_date = fields.Datetime.now() - timedelta(days=1)
        lot.write({'expiration_date': past_date})

        self.assertTrue(lot.is_expired, "Lot must now be marked expired.")

        # Trigger disposal movement
        lot._action_move_to_disposal()

        # Check warehouse disposal location
        dispose_loc = self.warehouse._get_or_create_dispose_location()
        self.assertTrue(dispose_loc, "Warehouse should have a disposal location.")

        # Verify stock has moved to disposal location
        quant_disposal = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', dispose_loc.id),
        ])
        self.assertEqual(quant_disposal.quantity, 10.0, "Stock should be transferred to disposal location.")

        # Verify no remaining stock in original stock location
        quant_original = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', self.stock_loc.id),
        ])
        self.assertEqual(sum(quant_original.mapped('quantity')), 0.0, "Original location should have 0 units.")

        # Verify on-hand quantity of product and lot is preserved in disposal location
        self.assertEqual(self.product.qty_available, 10.0, "Product on-hand quantity should remain 10.0 after disposal.")
        self.assertEqual(lot.product_qty, 10.0, "Lot on-hand quantity should remain 10.0 after disposal.")
        self.assertEqual(lot.lot_status, 'disposal', "Lot status should be moved to disposal.")

    def test_03_cron_move_expired_lots_to_disposal(self):
        """Test the automated scheduled cron sweeping all expired lots."""
        past_date = fields.Datetime.now() - timedelta(days=2)
        lot = self.env['stock.lot'].create({
            'name': 'LOT-CRON-EXP-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': past_date,
        })

        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 5.0, lot_id=lot)

        # Run cron method
        self.env['stock.lot']._cron_move_expired_lots_to_disposal()

        dispose_loc = self.warehouse._get_or_create_dispose_location()
        quant_disposal = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', dispose_loc.id),
        ])
        self.assertEqual(quant_disposal.quantity, 5.0, "Cron should have moved expired stock to disposal location.")
        self.assertEqual(self.product.qty_available, 5.0, "Product on-hand quantity should remain 5.0 after cron disposal.")
        self.assertEqual(lot.product_qty, 5.0, "Lot on-hand quantity should remain 5.0 after cron disposal.")
        self.assertEqual(lot.lot_status, 'disposal', "Cron should set lot status to disposal.")

    def test_04_move_to_disposal_state_keeps_onhand_quantity(self):
        """Test moving a lot or batch to disposal state keeps its quantity in on-hand quantity."""
        lot = self.env['stock.lot'].create({
            'name': 'LOT-STATE-DISP-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
        })
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 20.0, lot_id=lot)
        self.assertEqual(self.product.qty_available, 20.0, "Initial on-hand should be 20.")
        self.assertEqual(lot.product_qty, 20.0, "Initial lot quantity should be 20.")

        # Move lot to disposal state
        lot.write({'lot_status': 'disposal'})

        # Verify on-hand quantity is still 20
        self.assertEqual(self.product.qty_available, 20.0, "On-hand quantity must include stock moved to disposal state.")
        self.assertEqual(lot.product_qty, 20.0, "Lot on-hand quantity must remain 20.")
        self.assertEqual(lot.lot_status, 'disposal')

        # Verify stock resides in disposal location
        dispose_loc = self.warehouse._get_or_create_dispose_location()
        quant_disposal = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', dispose_loc.id),
        ])
        self.assertEqual(quant_disposal.quantity, 20.0, "Disposed quantity must be tracked in disposal location.")

    def test_05_disposal_keeps_onhand_quantity_for_disposal_location(self):
        """Test that batches in the disposal location are still included in on-hand quantity."""
        dispose_loc = self.warehouse._get_or_create_dispose_location()

        # Batch 1: Valid (not expired), in main stock (15 units)
        future_date = fields.Datetime.now() + timedelta(days=90)
        lot_valid = self.env['stock.lot'].create({
            'name': 'LOT-VALID-STOCK',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': future_date,
        })
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 15.0, lot_id=lot_valid)

        # Batch 2: Expired, in disposal location (10 units)
        past_date = fields.Datetime.now() - timedelta(days=10)
        lot_expired_disposed = self.env['stock.lot'].create({
            'name': 'LOT-EXP-DISPOSED',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': past_date,
        })
        self.env['stock.quant']._update_available_quantity(self.product, dispose_loc, 10.0, lot_id=lot_expired_disposed)

        # Batch 3: Valid (not expired), but placed in disposal location (5 units)
        # Should NOT be deducted because it is not expired
        lot_valid_disposed = self.env['stock.lot'].create({
            'name': 'LOT-VALID-DISPOSED',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': future_date,
        })
        self.env['stock.quant']._update_available_quantity(self.product, dispose_loc, 5.0, lot_id=lot_valid_disposed)

        # Batch 4: Expired, but still in main stock (8 units, not yet in disposal location)
        lot_expired_stock = self.env['stock.lot'].create({
            'name': 'LOT-EXP-NOT-YET-DISPOSED',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': past_date,
        })
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 8.0, lot_id=lot_expired_stock)

        # Total quants in internal locations = 15 + 10 + 5 + 8 = 38.0
        # All batches including those in disposal location remain in on-hand quantity.
        self.assertEqual(
            self.product.qty_available, 38.0,
            "Batches in disposal location should still be included in on-hand quantity."
        )
        self.assertEqual(lot_valid.product_qty, 15.0)
        self.assertEqual(lot_valid_disposed.product_qty, 5.0)
        self.assertEqual(lot_expired_stock.product_qty, 8.0)
        self.assertEqual(
            lot_expired_disposed.product_qty, 10.0,
            "Expired batch in disposal location should still show 10.0 on-hand."
        )

        # Now automatically move lot_expired_stock to disposal location
        lot_expired_stock._action_move_to_disposal()
        # On-hand remains 38.0 and lot_expired_stock.product_qty remains 8.0
        self.assertEqual(
            self.product.qty_available, 38.0,
            "Moving expired lot to disposal location should not reduce on-hand quantity."
        )
        self.assertEqual(lot_expired_stock.product_qty, 8.0)

    def test_06_sale_order_blocks_lot_in_disposal_location(self):
        """Test that creating a sale order with a lot in the disposal location raises ValidationError."""
        dispose_loc = self.warehouse._get_or_create_dispose_location()
        today = fields.Date.today()
        cust = self.env['customer'].create({
            'name': 'Test Pharma Customer',
            'customer_type': 'pharmacy',
            'email': 'disp_so_test@example.com',
            'pharmacy_license_no': 'DL-DISP-001',
            'pharmacy_license_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacy_license_expiry': today + timedelta(days=180),
            'pharmacist_name': 'Dr. Disp',
            'pharmacist_reg_no': 'SPC/DISP/001',
            'pharmacist_cert_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacist_cert_expiry': today + timedelta(days=180),
        })
        cust.action_send_request()
        cust.action_receive_documents()
        cust.action_approve()
        partner = cust.partner_id

        lot_disposed = self.env['stock.lot'].create({
            'name': 'LOT-SO-DISPOSED',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
        })
        self.env['stock.quant']._update_available_quantity(self.product, dispose_loc, 10.0, lot_id=lot_disposed)

        lot_valid = self.env['stock.lot'].create({
            'name': 'LOT-SO-VALID',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
        })
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 10.0, lot_id=lot_valid)

        with self.assertRaises(ValidationError):
            self.env['sale.order'].create({
                'partner_id': partner.id,
                'order_line': [(0, 0, {
                    'product_id': self.product.id,
                    'product_uom_qty': 1.0,
                    'lot_id': lot_disposed.id,
                })],
            })

        so_valid = self.env['sale.order'].create({
            'partner_id': partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1.0,
                'lot_id': lot_valid.id,
            })],
        })
        self.assertEqual(so_valid.order_line.lot_id, lot_valid)

    def test_07_lot_expiry_sync_and_shelf_life_block(self):
        """Test expiry_date/expiration_date sync and min_shelf_life_days block at reservation/validation."""
        today = fields.Date.today()
        lot_sync = self.env['stock.lot'].create({
            'name': 'LOT-SYNC-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiry_date': today + timedelta(days=20),
        })
        self.assertTrue(lot_sync.expiration_date)
        self.assertEqual(lot_sync.expiration_date.date(), today + timedelta(days=20))

        self.product.product_tmpl_id.min_shelf_life_days = 30
        self.env['stock.quant']._update_available_quantity(self.product, self.stock_loc, 5.0, lot_id=lot_sync)

        customer = self.env['customer'].create({
            'name': 'Shelf Life Customer',
            'customer_type': 'pharmacy',
            'email': 'shelflife@example.com',
            'pharmacy_license_no': 'DL-SL-001',
            'pharmacy_license_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacy_license_expiry': today + timedelta(days=180),
            'pharmacist_name': 'Dr. Shelf',
            'pharmacist_reg_no': 'SPC/SL/001',
            'pharmacist_cert_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacist_cert_expiry': today + timedelta(days=180),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()

        so = self.env['sale.order'].create({
            'partner_id': customer.partner_id.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 2.0,
            })],
        })
        so.action_confirm()
        picking = so.picking_ids[:1]
        self.assertEqual(picking.move_ids.quantity, 0.0, "Lot below min_shelf_life_days must not be reserved.")

        # Assigning manually and validating must raise ValidationError
        self.env['stock.move.line'].create({
            'move_id': picking.move_ids[:1].id,
            'picking_id': picking.id,
            'product_id': self.product.id,
            'product_uom_id': self.product.uom_id.id,
            'lot_id': lot_sync.id,
            'quantity': 2.0,
            'location_id': self.stock_loc.id,
            'location_dest_id': picking.location_dest_id.id,
            'company_id': self.env.company.id,
        })
        with self.assertRaises(UserError):
            picking.button_validate()
        # The old bypass key sent by a client opens nothing.
        with self.assertRaises(UserError):
            picking.with_context(pharma_qa_disposition=True).button_validate()

    def test_08_expiry_disposal_preserves_package_and_owner(self):
        """Expiry disposal of packaged and owned stock must not leave negative source quants."""
        past_date = fields.Datetime.now() - timedelta(days=5)
        lot = self.env['stock.lot'].create({
            'name': 'LOT-PKG-EXP-001',
            'product_id': self.product.id,
            'company_id': self.env.company.id,
            'expiration_date': past_date,
        })
        package = self.env['stock.package'].create({'name': 'PALLET-EXP-01'})
        owner = self.env['res.partner'].create({'name': 'Consignment Owner'})
        self.env['stock.quant']._update_available_quantity(
            self.product, self.stock_loc, 120.0, lot_id=lot, package_id=package, owner_id=owner,
        )
        lot._action_move_to_disposal()

        source_quants = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', self.stock_loc.id),
        ])
        self.assertTrue(all(q.quantity == 0.0 for q in source_quants))

        dispose_loc = self.warehouse.dispose_location_id
        dest_quants = self.env['stock.quant'].search([
            ('lot_id', '=', lot.id),
            ('location_id', '=', dispose_loc.id),
            ('quantity', '>', 0),
        ])
        self.assertEqual(len(dest_quants), 1)
        self.assertEqual(dest_quants.quantity, 120.0)
        self.assertEqual(dest_quants.package_id, package)
        self.assertEqual(dest_quants.owner_id, owner)

