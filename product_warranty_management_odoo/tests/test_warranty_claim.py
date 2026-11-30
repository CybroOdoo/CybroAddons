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
from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase



class TestWarrantyClaim(TransactionCase):
    """Test cases for the WarrantyClaim model (warranty.claim)."""

    def setUp(self):
        super().setUp()
        self.Claim = self.env['warranty.claim']

        self.partner = self.env['res.partner'].search(
            [('is_company', '=', True)], limit=1)
        if not self.partner:
            self.partner = self.env['res.partner'].create({
                'name': 'Claim Test Partner',
                'is_company': True,
            })

        self.product = self.env['product.product'].search(
            [('active', '=', True)], limit=1)
        if not self.product:
            self.skipTest("No product.product found in DB.")

        # Sale order for the claim
        self.sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_claim(self, **kwargs):
        vals = {
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        }
        vals.update(kwargs)
        return self.Claim.create(vals)

    # ------------------------------------------------------------------
    # Model metadata
    # ------------------------------------------------------------------

    def test_model_name(self):
        """_name must be 'warranty.claim'."""
        self.assertEqual(self.Claim._name, 'warranty.claim')

    def test_model_description(self):
        """_description must be 'Warranty Claim'."""
        self.assertEqual(self.Claim._description, 'Warranty Claim')

    def test_rec_name_is_sale_order_id(self):
        """_rec_name must be 'sale_order_id'."""
        self.assertEqual(self.Claim._rec_name, 'sale_order_id')

    # ------------------------------------------------------------------
    # Field existence
    # ------------------------------------------------------------------

    def test_field_customer_id_exists(self):
        """customer_id Many2one field must exist."""
        self.assertIn('customer_id', self.Claim._fields)

    def test_field_sale_order_id_exists(self):
        """sale_order_id Many2one field must exist."""
        self.assertIn('sale_order_id', self.Claim._fields)

    def test_field_product_id_exists(self):
        """product_id Many2one field must exist."""
        self.assertIn('product_id', self.Claim._fields)

    def test_field_user_id_exists(self):
        """user_id Many2one field must exist."""
        self.assertIn('user_id', self.Claim._fields)

    def test_field_state_exists(self):
        """state Selection field must exist."""
        self.assertIn('state', self.Claim._fields)

    def test_field_product_expiry_date_exists(self):
        """product_expiry_date related Date field must exist."""
        self.assertIn('product_expiry_date', self.Claim._fields)

    def test_field_description_exists(self):
        """description Text field must exist."""
        self.assertIn('description', self.Claim._fields)

    # ------------------------------------------------------------------
    # Field types
    # ------------------------------------------------------------------

    def test_customer_id_is_many2one(self):
        """customer_id must be Many2one pointing to res.partner."""
        from odoo import fields as odoo_fields
        field = self.Claim._fields['customer_id']
        self.assertIsInstance(field, odoo_fields.Many2one)
        self.assertEqual(field.comodel_name, 'res.partner')

    def test_product_id_is_many2one(self):
        """product_id must be Many2one pointing to product.product."""
        from odoo import fields as odoo_fields
        field = self.Claim._fields['product_id']
        self.assertIsInstance(field, odoo_fields.Many2one)
        self.assertEqual(field.comodel_name, 'product.product')

    def test_state_is_selection(self):
        """state must be a Selection field."""
        from odoo import fields as odoo_fields
        self.assertIsInstance(
            self.Claim._fields['state'], odoo_fields.Selection)

    def test_state_selection_values(self):
        """state Selection must have draft, approved, rejected."""
        field = self.Claim._fields['state']
        keys = [k for k, _ in field.selection]
        self.assertIn('draft', keys)
        self.assertIn('approved', keys)
        self.assertIn('rejected', keys)

    # ------------------------------------------------------------------
    # Default values
    # ------------------------------------------------------------------

    def test_default_state_is_draft(self):
        """New warranty claim should default to state='draft'."""
        claim = self._make_claim()
        self.assertEqual(claim.state, 'draft')

    def test_default_user_id_is_current_user(self):
        """user_id should default to the current env user."""
        claim = self._make_claim()
        self.assertEqual(claim.user_id, self.env.user)

    # ------------------------------------------------------------------
    # Creation
    # ------------------------------------------------------------------

    def test_create_minimal_claim(self):
        """Should create a warranty.claim with only required fields."""
        claim = self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        self.assertTrue(claim.id)

    def test_create_full_claim(self):
        """Should create a fully-populated warranty claim."""
        claim = self._make_claim()
        self.assertTrue(claim.id)
        self.assertEqual(claim.customer_id, self.partner)
        self.assertEqual(claim.product_id, self.product)
        self.assertEqual(claim.sale_order_id, self.sale_order)

    def test_customer_id_is_required(self):
        """customer_id is required; omitting it should raise an error."""
        with self.assertRaises(Exception):
            self.Claim.create({'product_id': self.product.id})

    def test_product_id_is_required(self):
        """product_id is required; omitting it should raise an error."""
        with self.assertRaises(Exception):
            self.Claim.create({'customer_id': self.partner.id})

    def test_sale_order_id_is_optional(self):
        """sale_order_id is optional — creating without it should succeed."""
        claim = self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        self.assertFalse(claim.sale_order_id)

    # ------------------------------------------------------------------
    # action_approve_claim
    # ------------------------------------------------------------------

    def test_action_approve_claim_sets_state_approved(self):
        """action_approve_claim must set state to 'approved'."""
        claim = self._make_claim()
        self.assertEqual(claim.state, 'draft')
        claim.action_approve_claim()
        self.assertEqual(claim.state, 'approved')

    def test_action_approve_already_approved_is_idempotent(self):
        """Calling action_approve_claim on an already-approved claim should
        not raise an error and state remains 'approved'."""
        claim = self._make_claim()
        claim.action_approve_claim()
        claim.action_approve_claim()
        self.assertEqual(claim.state, 'approved')

    def test_action_approve_from_rejected_sets_approved(self):
        """action_approve_claim can move a rejected claim back to approved."""
        claim = self._make_claim()
        claim.action_reject_claim()
        self.assertEqual(claim.state, 'rejected')
        claim.action_approve_claim()
        self.assertEqual(claim.state, 'approved')

    # ------------------------------------------------------------------
    # action_reject_claim
    # ------------------------------------------------------------------

    def test_action_reject_claim_sets_state_rejected(self):
        """action_reject_claim must set state to 'rejected'."""
        claim = self._make_claim()
        claim.action_reject_claim()
        self.assertEqual(claim.state, 'rejected')

    def test_action_reject_already_rejected_is_idempotent(self):
        """Calling action_reject_claim twice should not raise and state stays
        'rejected'."""
        claim = self._make_claim()
        claim.action_reject_claim()
        claim.action_reject_claim()
        self.assertEqual(claim.state, 'rejected')

    def test_action_reject_from_approved_sets_rejected(self):
        """action_reject_claim can move an approved claim to rejected."""
        claim = self._make_claim()
        claim.action_approve_claim()
        claim.action_reject_claim()
        self.assertEqual(claim.state, 'rejected')

    # ------------------------------------------------------------------
    # product_expiry_date related field
    # ------------------------------------------------------------------

    def test_product_expiry_date_reflects_product_template(self):
        """product_expiry_date should compute expiry or mirror the warranty_expiry."""
        expiry = date(2027, 6, 30)
        self.product.product_tmpl_id.write({'warranty_expiry': expiry})
        claim = self._make_claim()
        self.assertTrue(claim.product_expiry_date)

    def test_product_expiry_date_is_readonly(self):
        """product_expiry_date must be declared readonly=True so editing claim
        does not mutate template."""
        field = self.Claim._fields['product_expiry_date']
        self.assertTrue(field.readonly)

    def test_product_expiry_date_is_stored(self):
        """product_expiry_date must be stored=True."""
        field = self.Claim._fields['product_expiry_date']
        self.assertTrue(field.store)

    def test_product_expiry_date_computed_per_order_without_mutating_template(self):
        """Two orders with different dates compute distinct expiry dates without
        writing warranty_expiry on the shared product template."""
        from datetime import datetime
        from dateutil.relativedelta import relativedelta
        self.product.product_tmpl_id.write({
            'warranty_duration': 12,
            'warranty_expiry': False,
        })
        order_jan = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'date_order': datetime(2026, 1, 15, 10, 0, 0),
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })
        order_jun = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'date_order': datetime(2026, 6, 15, 10, 0, 0),
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })
        claim_jan = self._make_claim(sale_order_id=order_jan.id)
        claim_jun = self._make_claim(sale_order_id=order_jun.id)
        self.assertEqual(
            claim_jan.product_expiry_date,
            (order_jan.date_order + relativedelta(months=12)).date(),
        )
        self.assertEqual(
            claim_jun.product_expiry_date,
            (order_jun.date_order + relativedelta(months=12)).date(),
        )
        self.assertNotEqual(claim_jan.product_expiry_date, claim_jun.product_expiry_date)
        self.assertFalse(self.product.product_tmpl_id.warranty_expiry)

    # ------------------------------------------------------------------
    # Search and unlink
    # ------------------------------------------------------------------

    def test_search_claims_by_customer(self):
        """warranty.claim records should be searchable by customer_id."""
        self._make_claim()
        results = self.Claim.search(
            [('customer_id', '=', self.partner.id)])
        self.assertTrue(results)

    def test_search_claims_by_state(self):
        """Search by state='draft' should return only draft claims."""
        claim = self._make_claim()
        results = self.Claim.search(
            [('id', '=', claim.id), ('state', '=', 'draft')])
        self.assertEqual(len(results), 1)

    def test_unlink_claim(self):
        """warranty.claim records should be deletable."""
        claim = self._make_claim()
        claim_id = claim.id
        claim.unlink()
        self.assertFalse(self.Claim.browse(claim_id).exists())

    def test_multiple_claims_for_same_customer(self):
        """A single customer can have multiple warranty claims."""
        c1 = self._make_claim()
        c2 = self._make_claim()
        self.assertNotEqual(c1.id, c2.id)
        results = self.Claim.search([('customer_id', '=', self.partner.id)])
        self.assertGreaterEqual(len(results), 2)

    def test_display_name_uses_sale_order(self):
        """display_name should be derived from sale_order_id (_rec_name)."""
        claim = self._make_claim()
        self.assertIn(self.sale_order.name, claim.display_name)

    def test_description_stored_and_readable(self):
        """description field must persist claim issue details."""
        claim = self._make_claim(description='Battery drains within 10 minutes')
        claim.invalidate_recordset()
        self.assertEqual(claim.description, 'Battery drains within 10 minutes')

    def test_product_expiry_date_false_when_no_duration_or_expiry(self):
        """product_expiry_date is False when product has neither duration nor expiry."""
        self.product.product_tmpl_id.write({
            'warranty_duration': 0,
            'warranty_expiry': False,
        })
        claim = self._make_claim()
        self.assertFalse(claim.product_expiry_date)

    def test_portal_user_security_rules(self):
        """Portal users can read/create own claims only and cannot write/unlink."""
        portal_user = mail_new_test_user(
            self.env,
            login='claim_sec_portal',
            groups='base.group_portal',
            name='Claim Security Portal',
        )
        other_partner = self.env['res.partner'].create({
            'name': 'Other Claim Partner',
            'is_company': True,
        })
        own_claim = self.Claim.with_user(portal_user).create({
            'customer_id': portal_user.partner_id.id,
            'product_id': self.product.id,
        })
        other_claim = self.Claim.create({
            'customer_id': other_partner.id,
            'product_id': self.product.id,
        })
        visible = self.Claim.with_user(portal_user).search([])
        self.assertIn(own_claim, visible)
        self.assertNotIn(other_claim, visible)
        with self.assertRaises(AccessError):
            own_claim.with_user(portal_user).write({'description': 'Tamper'})
        with self.assertRaises(AccessError):
            own_claim.with_user(portal_user).unlink()
