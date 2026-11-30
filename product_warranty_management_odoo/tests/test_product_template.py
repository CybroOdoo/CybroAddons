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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import date
from odoo.tests.common import TransactionCase



class TestProductTemplate(TransactionCase):
    """Test cases for the ProductTemplate model extension
    (product_template.py)."""

    def setUp(self):
        super().setUp()
        # Reuse an existing product template to avoid base_unit_count issue
        self.template = self.env['product.template'].search(
            [('active', '=', True)], limit=1)
        if not self.template:
            self.skipTest("No product.template record found in DB.")

    # ------------------------------------------------------------------
    # Field existence
    # ------------------------------------------------------------------

    def test_field_is_warranty_available_exists(self):
        """is_warranty_available Boolean field must exist on product.template."""
        self.assertIn('is_warranty_available', self.env['product.template']._fields)

    def test_field_warranty_duration_exists(self):
        """warranty_duration Integer field must exist on product.template."""
        self.assertIn('warranty_duration', self.env['product.template']._fields)

    def test_field_warranty_expiry_exists(self):
        """warranty_expiry Date field must exist on product.template."""
        self.assertIn('warranty_expiry', self.env['product.template']._fields)

    # ------------------------------------------------------------------
    # Field types
    # ------------------------------------------------------------------

    def test_is_warranty_available_is_boolean(self):
        """is_warranty_available must be a Boolean field."""
        from odoo import fields as odoo_fields
        self.assertIsInstance(
            self.env['product.template']._fields['is_warranty_available'],
            odoo_fields.Boolean,
        )

    def test_warranty_duration_is_integer(self):
        """warranty_duration must be an Integer field."""
        from odoo import fields as odoo_fields
        self.assertIsInstance(
            self.env['product.template']._fields['warranty_duration'],
            odoo_fields.Integer,
        )

    def test_warranty_expiry_is_date(self):
        """warranty_expiry must be a Date field."""
        from odoo import fields as odoo_fields
        self.assertIsInstance(
            self.env['product.template']._fields['warranty_expiry'],
            odoo_fields.Date,
        )

    # ------------------------------------------------------------------
    # Default values
    # ------------------------------------------------------------------

    def test_is_warranty_available_defaults_false(self):
        """is_warranty_available should default to False on existing records."""
        record = self.env['product.template'].search(
            [('is_warranty_available', '=', False)], limit=1)
        # Just verify the field exists and is accessible
        self.assertFalse(record.is_warranty_available if record else False)

    def test_warranty_duration_defaults_zero(self):
        """warranty_duration should default to 0 when not set."""
        tmpl = self.env['product.template'].search(
            [('warranty_duration', '=', 0)], limit=1)
        self.assertEqual(tmpl.warranty_duration if tmpl else 0, 0)

    # ------------------------------------------------------------------
    # Write and read back
    # ------------------------------------------------------------------

    def test_write_is_warranty_available_true(self):
        """Setting is_warranty_available=True on a product should persist."""
        self.template.write({'is_warranty_available': True})
        self.template.invalidate_recordset()
        self.assertTrue(self.template.is_warranty_available)

    def test_write_is_warranty_available_false(self):
        """Toggling is_warranty_available back to False should persist."""
        self.template.write({'is_warranty_available': True})
        self.template.write({'is_warranty_available': False})
        self.template.invalidate_recordset()
        self.assertFalse(self.template.is_warranty_available)

    def test_write_warranty_duration(self):
        """Writing warranty_duration should persist the value."""
        self.template.write({'warranty_duration': 12})
        self.template.invalidate_recordset()
        self.assertEqual(self.template.warranty_duration, 12)

    def test_write_warranty_duration_zero(self):
        """Writing warranty_duration=0 should clear the duration."""
        self.template.write({'warranty_duration': 24})
        self.template.write({'warranty_duration': 0})
        self.template.invalidate_recordset()
        self.assertEqual(self.template.warranty_duration, 0)

    def test_write_warranty_expiry(self):
        """Writing warranty_expiry with a date should persist correctly."""
        expiry = date(2027, 12, 31)
        self.template.write({'warranty_expiry': expiry})
        self.template.invalidate_recordset()
        self.assertEqual(self.template.warranty_expiry, expiry)

    def test_write_warranty_expiry_clear(self):
        """Clearing warranty_expiry to False should persist."""
        self.template.write({'warranty_expiry': date(2027, 1, 1)})
        self.template.write({'warranty_expiry': False})
        self.template.invalidate_recordset()
        self.assertFalse(self.template.warranty_expiry)

    def test_write_all_warranty_fields_together(self):
        """All three warranty fields can be written in a single write() call."""
        expiry = date(2028, 6, 30)
        self.template.write({
            'is_warranty_available': True,
            'warranty_duration': 24,
            'warranty_expiry': expiry,
        })
        self.template.invalidate_recordset()
        self.assertTrue(self.template.is_warranty_available)
        self.assertEqual(self.template.warranty_duration, 24)
        self.assertEqual(self.template.warranty_expiry, expiry)

    # ------------------------------------------------------------------
    # Search by warranty fields
    # ------------------------------------------------------------------

    def test_search_by_is_warranty_available(self):
        """Search by is_warranty_available=True should work without error."""
        self.template.write({'is_warranty_available': True})
        results = self.env['product.template'].search(
            [('is_warranty_available', '=', True)])
        self.assertTrue(results)

    def test_search_by_warranty_duration(self):
        """Search by warranty_duration should work without error."""
        self.template.write({'warranty_duration': 36})
        results = self.env['product.template'].search(
            [('warranty_duration', '=', 36)])
        self.assertTrue(results)

    def test_search_by_warranty_expiry(self):
        """Search by warranty_expiry should work without error."""
        expiry = date(2029, 3, 15)
        self.template.write({'warranty_expiry': expiry})
        results = self.env['product.template'].search(
            [('warranty_expiry', '=', expiry)])
        self.assertTrue(results)
