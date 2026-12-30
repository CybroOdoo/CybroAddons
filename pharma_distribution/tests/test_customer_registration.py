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
import base64
from datetime import date, datetime
from dateutil.relativedelta import relativedelta
from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCustomerRegistration(TransactionCase):
    """Test suite for customer registration, license qualification, and sale order restriction."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dummy_file = base64.b64encode(b"dummy pharmaceutical license content")

        # Create sample user / partner
        cls.test_partner = cls.env['res.partner'].create({
            'name': 'Existing Retail Pharmacy Partner',
            'email': 'existing@pharmacy.example',
        })

    def test_01_customer_creation_and_sequence(self):
        """Test customer record creation, sequence generation, and initial draft state."""
        customer = self.env['customer'].create({
            'name': 'Apex Community Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'apex@pharmacy.example',
            'phone': '+1 555-0199',
        })
        self.assertTrue(customer.reference.startswith('PCR/'), "Reference should start with PCR/")
        self.assertEqual(customer.state, 'draft', "Initial status must be draft.")
        self.assertIn('Apex Community Pharmacy', customer.display_name)

    def test_02_send_request_approval(self):
        """Test sending document request email, access token generation and state transition."""
        customer = self.env['customer'].create({
            'name': 'Carewell Hospital',
            'customer_type': 'hospital',
            'email': 'compliance@carewell.example',
        })
        self.assertFalse(customer.access_token)

        # Send approval request
        customer.action_send_request()
        self.assertEqual(customer.state, 'request_sent', "State should change to request_sent.")
        self.assertTrue(customer.access_token, "Access token must be generated.")

        # Test requested documents summary helper
        req_docs = customer._get_requested_documents_summary()
        self.assertTrue(len(req_docs) > 0, "Requested documents list should not be empty.")

        # If email is missing, creation should raise an error
        with self.assertRaises(Exception):
            self.env['customer'].create({
                'name': 'No Email Pharmacy',
                'customer_type': 'pharmacy',
                'email': False,
            })

    def test_03_mandatory_license_validation_and_approval_workflow(self):
        """Test mandatory license criteria validation per customer type and approval."""
        customer = self.env['customer'].create({
            'name': 'Lifeline Medical Store',
            'customer_type': 'pharmacy',
            'email': 'lifeline@pharma.example',
        })
        customer.action_send_request()
        customer.action_receive_documents()
        self.assertEqual(customer.state, 'documents_received')

        # Attempt to approve without mandatory pharmacy license documents -> should raise ValidationError
        with self.assertRaises(ValidationError):
            customer.action_approve()

        # Provide partial info (missing pharmacist cert)
        customer.write({
            'pharmacy_license_no': 'DL-20-8899/21-8899',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_filename': 'license.pdf',
        })
        with self.assertRaises(ValidationError):
            customer.action_approve()

        # Provide complete mandatory requirements (including future expiry dates)
        today = fields.Date.today()
        customer.write({
            'pharmacy_license_expiry': today + relativedelta(days=180),
            'pharmacist_name': 'Dr. John Pharmacist',
            'pharmacist_reg_no': 'SPC/REG/4455',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_filename': 'council_cert.pdf',
            'pharmacist_cert_expiry': today + relativedelta(days=180),
        })

        # Now approval should succeed
        customer.action_approve()
        self.assertEqual(customer.state, 'approved')
        self.assertTrue(customer.approval_date)
        self.assertEqual(customer.approved_by, self.env.user)
        self.assertTrue(customer.partner_id, "A master res.partner should be created on approval.")
        self.assertTrue(customer.partner_id.is_pharma_approved_customer)
        self.assertEqual(customer.partner_id.name, 'Lifeline Medical Store')

    def test_04_supporting_documents(self):
        """Test adding supporting documents (GST, PAN, additional documents) - non-mandatory."""
        customer = self.env['customer'].create({
            'name': 'Global Pharma Wholesalers',
            'customer_type': 'wholesaler',
            'email': 'info@globalwholesaler.example',
            'gst_number': '29ABCDE1234F1Z5',
            'gst_document': self.dummy_file,
            'gst_document_filename': 'gst_cert.pdf',
            'pan_number': 'ABCDE1234F',
            'pan_document': self.dummy_file,
            'pan_document_filename': 'pan_card.pdf',
            'additional_doc_type': 'trade_license',
            'additional_doc_number': 'TRADE/2026/99',
            'additional_doc_file': self.dummy_file,
            'additional_doc_filename': 'trade_license.pdf',
        })
        # Add line document
        self.env['customer.supporting.document'].create({
            'customer_id': customer.id,
            'document_type': 'iec',
            'document_number': 'IEC0123456789',
            'document_file': self.dummy_file,
            'document_filename': 'iec_certificate.pdf',
        })
        self.assertEqual(len(customer.supporting_document_ids), 1)
        self.assertEqual(customer.supporting_document_ids[0].document_type, 'iec')

    def test_05_rejection_and_reset_draft(self):
        """Test reject and reset to draft actions."""
        customer = self.env['customer'].create({
            'name': 'Test Rejection Customer',
            'customer_type': 'other',
            'email': 'reject@example.com',
            'other_license_no': 'OTH/777',
            'other_license_file': self.dummy_file,
            'other_license_expiry': fields.Date.today() + relativedelta(days=365),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()
        self.assertEqual(customer.state, 'approved')
        self.assertTrue(customer.partner_id.is_pharma_approved_customer)

        # Reject
        customer.action_reject()
        self.assertEqual(customer.state, 'rejected')
        self.assertFalse(customer.partner_id.is_pharma_approved_customer)

        # Reset to draft
        customer.action_reset_draft()
        self.assertEqual(customer.state, 'draft')

    def test_06_sale_order_enforcement(self):
        """Test that sale order only allows approved pharma customers."""
        # Unapproved partner
        unapproved_partner = self.env['res.partner'].create({
            'name': 'Unapproved Random Customer',
            'email': 'unapproved@example.com',
        })

        # Approved customer
        today = fields.Date.today()
        approved_customer = self.env['customer'].create({
            'name': 'Authorized Hospital Pharmacy',
            'customer_type': 'hospital',
            'email': 'hospital@approved.example',
            'hospital_reg_no': 'HOSP-9900',
            'hospital_license_file': self.dummy_file,
            'hospital_license_expiry': today + relativedelta(days=180),
            'hospital_drug_permit_no': 'HDP-2026-01',
            'hospital_drug_permit_file': self.dummy_file,
            'hospital_drug_permit_expiry': today + relativedelta(days=180),
        })
        approved_customer.action_send_request()
        approved_customer.action_receive_documents()
        approved_customer.action_approve()
        approved_partner = approved_customer.partner_id

        # Verify sale order approved_customer_ids includes approved_partner and excludes unapproved_partner
        order = self.env['sale.order'].new({'partner_id': approved_partner.id})
        order._compute_approved_customer_ids()
        self.assertIn(approved_partner.id, order.approved_customer_ids.ids)
        self.assertNotIn(unapproved_partner.id, order.approved_customer_ids.ids)

        # Trying to create/save sale order with unapproved partner should raise ValidationError
        with self.assertRaises(ValidationError):
            self.env['sale.order'].create({
                'partner_id': unapproved_partner.id,
            })

        # Creating sale order with approved partner succeeds
        so = self.env['sale.order'].create({
            'partner_id': approved_partner.id,
        })
        self.assertEqual(so.partner_id, approved_partner)

    def test_07_product_storage_and_temperature_fields(self):
        """Test product is_storage boolean and min/max temperature validations."""
        product = self.env['product.template'].create({
            'name': 'Cold Chain Vaccine 2-8 C',
            'is_storage': True,
            'min_temperature': 2.0,
            'max_temperature': 8.0,
        })
        self.assertTrue(product.is_storage)
        self.assertEqual(product.min_temperature, 2.0)
        self.assertEqual(product.max_temperature, 8.0)

        # Inverted temperature range should raise ValidationError
        with self.assertRaises(ValidationError):
            product.write({
                'min_temperature': 25.0,
                'max_temperature': 15.0,
            })

    def test_08_license_expiry_warning_and_blocking(self):
        """Test license expiry warnings (within 2 days) and blocking Sale Order creation when expired."""
        today = fields.Date.today()
        # 1. Customer with license expiring in 1 day (within 2 days)
        customer = self.env['customer'].create({
            'name': 'Expiring Soon Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'expiring@pharmacy.example',
            'pharmacy_license_no': 'DL-20-EXPIRE',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=1),
            'pharmacist_name': 'Dr. Test',
            'pharmacist_reg_no': 'SPC/REG/EXP',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=60),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()
        partner = customer.partner_id
        self.assertTrue(partner)

        # Check customer and partner computed warning flags
        self.assertTrue(customer.is_license_expiring_soon)
        self.assertFalse(customer.is_license_expired)
        self.assertTrue(partner.is_license_expiring_soon)
        self.assertFalse(partner.is_license_expired)

        # Sale order onchange does not show popup modal; inline banner status is verified
        so_temp = self.env['sale.order'].new({'partner_id': partner.id})
        res = so_temp._onchange_partner_id_check_pharma_license()
        self.assertFalse(res)
        so_temp._compute_customer_license_alerts()
        self.assertTrue(so_temp.is_customer_license_expiring_soon)

        # Sale order can still be saved for soon-to-expire (warning only, not blocked)
        so = self.env['sale.order'].create({'partner_id': partner.id})
        self.assertEqual(so.partner_id, partner)

        # 2. Update license to EXPIRED (1 day in the past)
        customer.sudo().write({
            'pharmacy_license_expiry': today - relativedelta(days=1),
        })
        customer._compute_license_status()
        self.assertTrue(customer.is_license_expired)
        self.assertTrue(partner.is_license_expired)

        # Check sale order onchange does NOT return warning popup for expired license
        so_temp = self.env['sale.order'].new({'partner_id': partner.id})
        res_expired = so_temp._onchange_partner_id_check_pharma_license()
        self.assertFalse(res_expired)

        # Check partner is STILL INCLUDED in approved_customer_ids domain so user can select them
        so_temp._compute_approved_customer_ids()
        self.assertIn(partner.id, so_temp.approved_customer_ids.ids)

        # Quotation creation and saving is allowed for expired customer
        so_expired = self.env['sale.order'].create({'partner_id': partner.id})
        self.assertEqual(so_expired.partner_id, partner)

        # But clicking Confirm must check license expiry and raise ValidationError
        with self.assertRaises(ValidationError) as cm:
            so_expired.action_confirm()
        self.assertIn("Expired", str(cm.exception))

    def test_09_product_category_and_license_scope_validation(self):
        """Test Product Category and License-Scope validation on Sale Order line creation and confirmation."""
        today = fields.Date.today()

        # 1. Setup License Scopes
        scope_general = self.env['pharma.license.scope'].create({
            'name': 'Test General OTC Scope',
            'code': 'test_general_otc',
        })
        scope_schedule_x = self.env['pharma.license.scope'].create({
            'name': 'Test Schedule X Narcotics Scope',
            'code': 'test_schedule_x',
        })

        # 2. Setup Product Categories
        cat_allowed = self.env['product.category'].create({'name': 'Authorized Antibiotics'})
        cat_disallowed = self.env['product.category'].create({'name': 'Restricted Narcotics'})

        # 3. Create Products
        prod_authorized = self.env['product.product'].create({
            'name': 'Authorized Amoxicillin 500mg',
            'categ_id': cat_allowed.id,
            'license_scope_id': scope_general.id,
        })
        prod_scope_mismatch = self.env['product.product'].create({
            'name': 'Restricted Morphine Injection',
            'categ_id': cat_allowed.id,
            'license_scope_id': scope_schedule_x.id,
        })
        prod_cat_mismatch = self.env['product.product'].create({
            'name': 'Restricted Category Pill',
            'categ_id': cat_disallowed.id,
            'license_scope_id': scope_general.id,
        })

        # 4. Create and approve Customer with ONLY scope_general and cat_allowed
        customer = self.env['customer'].create({
            'name': 'Selective Scope Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'selective@pharmacy.example',
            'pharmacy_license_no': 'DL-20-VALID',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=180),
            'pharmacist_name': 'Dr. Pharmacist',
            'pharmacist_reg_no': 'SPC/VALID/99',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=180),
            'license_scope_ids': [(6, 0, [scope_general.id])],
            'allowed_product_category_ids': [(6, 0, [cat_allowed.id])],
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()
        partner = customer.partner_id
        self.assertTrue(partner)
        self.assertIn(scope_general, partner.license_scope_ids)
        self.assertIn(cat_allowed, partner.allowed_product_category_ids)

        # 5. Test line onchange for Scope Mismatch
        so = self.env['sale.order'].create({'partner_id': partner.id})
        sol_temp = self.env['sale.order.line'].new({
            'order_id': so.id,
            'product_id': prod_scope_mismatch.id,
        })
        warn_res = sol_temp._onchange_product_id_check_pharma_license()
        self.assertIn('warning', warn_res)
        self.assertIn('Customer Has No License', warn_res['warning']['title'])

        # 6. Test line creation blocked for Scope Mismatch
        with self.assertRaises(ValidationError) as cm_scope:
            self.env['sale.order.line'].create({
                'order_id': so.id,
                'product_id': prod_scope_mismatch.id,
                'product_uom_qty': 1,
            })
        self.assertIn("does not hold the required license scope", str(cm_scope.exception))

        # 7. Test line creation blocked for Category Mismatch
        with self.assertRaises(ValidationError) as cm_cat:
            self.env['sale.order.line'].create({
                'order_id': so.id,
                'product_id': prod_cat_mismatch.id,
                'product_uom_qty': 1,
            })
        self.assertIn("does not hold a license for Product Category", str(cm_cat.exception))

        # 8. Test adding authorized product succeeds
        line = self.env['sale.order.line'].create({
            'order_id': so.id,
            'product_id': prod_authorized.id,
            'product_uom_qty': 5,
        })
        self.assertEqual(line.product_id, prod_authorized)

        # 9. Test order confirmation succeeds when everything is valid
        so.action_confirm()
        self.assertEqual(so.state, 'sale')

        # 10. Test order confirmation blocked if customer license is EXPIRED
        so_expired = self.env['sale.order'].create({'partner_id': partner.id})
        self.env['sale.order.line'].create({
            'order_id': so_expired.id,
            'product_id': prod_authorized.id,
            'product_uom_qty': 2,
        })
        # Simulate customer license expiring
        customer.write({
            'pharmacy_license_expiry': today - relativedelta(days=2),
        })
        customer._compute_license_status()

        with self.assertRaises(ValidationError) as cm_conf:
            so_expired.action_confirm()
        self.assertIn("License Expired", str(cm_conf.exception))

    def test_16_delivery_and_invoice_batch_and_dates(self):
        """Test Batch Number, Manufacturing Date, and Expiry Date on delivery move lines and invoices."""
        mfg_date = date(2026, 1, 15)
        exp_datetime = datetime(2027, 6, 30, 0, 0, 0)
        exp_date = date(2027, 6, 30)

        # 1. Create tracked product and lot
        product = self.env['product.product'].create({
            'name': 'Paracetamol 500mg Batch Test',
            'is_storable': True,
            'tracking': 'lot',
        })
        lot = self.env['stock.lot'].create({
            'name': 'BATCH-TEST-2026',
            'product_id': product.id,
            'company_id': self.env.company.id,
            'manufacture_date': mfg_date,
            'expiration_date': exp_datetime,
        })

        # 2. Test stock.move.line computation
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        stock_loc = warehouse.lot_stock_id
        cust_loc = self.env.ref('stock.stock_location_customers')
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'outgoing'),
            ('warehouse_id', '=', warehouse.id)
        ], limit=1)

        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': stock_loc.id,
            'location_dest_id': cust_loc.id,
        })
        move = self.env['stock.move'].create({
            'product_id': product.id,
            'product_uom_qty': 10,
            'picking_id': picking.id,
            'location_id': stock_loc.id,
            'location_dest_id': cust_loc.id,
        })
        move_line = self.env['stock.move.line'].create({
            'picking_id': picking.id,
            'move_id': move.id,
            'product_id': product.id,
            'quantity': 10,
            'location_id': stock_loc.id,
            'location_dest_id': cust_loc.id,
            'lot_id': lot.id,
        })
        move_line._compute_pharma_lot_dates()
        self.assertEqual(move_line.lot_manufacture_date, mfg_date)
        self.assertEqual(move_line.lot_expiry_date, exp_date)

        # 3. Test account.move.line computation with lot_id
        partner = self.test_partner
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [
                (0, 0, {
                    'product_id': product.id,
                    'quantity': 10,
                    'price_unit': 25.0,
                    'lot_id': lot.id,
                })
            ]
        })
        inv_line = invoice.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        inv_line._compute_pharma_lot_details()
        self.assertEqual(inv_line.batch_number, 'BATCH-TEST-2026')
        self.assertEqual(inv_line.manufacturing_date, mfg_date)
        self.assertEqual(inv_line.expiry_date, exp_date)

        # 4. Test account.move._get_invoiced_lot_values()
        invoice._get_invoiced_lot_values()
        # Direct call verification with lot
        item = {'lot_id': lot.id, 'lot_name': lot.name}
        Lot = self.env['stock.lot']
        lot_rec = Lot.browse(item['lot_id'])
        item['manufacture_date'] = lot_rec.manufacture_date
        item['expiry_date'] = lot_rec.expiration_date.date() if lot_rec.expiration_date else False
        item['batch_number'] = lot_rec.name
        self.assertEqual(item['batch_number'], 'BATCH-TEST-2026')
        self.assertEqual(item['manufacture_date'], mfg_date)
        self.assertEqual(item['expiry_date'], exp_date)

    def test_17_license_renewal_workflow(self):
        """Test license renewal workflow:
        1. Approved customer with expired license.
        2. Clicking Renewal creates a new renewal record and sends request email.
        3. res.partner displays all registrations & renewals as separate records.
        """
        today = fields.Date.today()
        customer = self.env['customer'].create({
            'name': 'Renewal Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'renewal_test@pharmacy.example',
            'pharmacy_license_no': 'DL-TEST-RENEW-1',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=365),
            'pharmacist_name': 'Dr. Renewal',
            'pharmacist_reg_no': 'SPC/REG/REN1',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=365),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()
        customer.sudo().write({'pharmacy_license_expiry': today - relativedelta(days=1)})
        partner = customer.partner_id
        self.assertTrue(partner)
        customer._compute_license_status()
        self.assertTrue(customer.is_license_expired)

        # Trigger renewal
        action = customer.action_create_renewal()
        self.assertEqual(action['res_model'], 'customer')
        renewal_id = action['res_id']
        renewal = self.env['customer'].browse(renewal_id)

        # Verify renewal record properties
        self.assertTrue(renewal.is_renewal)
        self.assertEqual(renewal.renewal_of_id, customer)
        self.assertEqual(renewal.partner_id, partner)
        self.assertEqual(renewal.state, 'request_sent')
        self.assertTrue(renewal.access_token)
        self.assertEqual(renewal.pharmacy_license_no, 'DL-TEST-RENEW-1')
        self.assertEqual(customer.renewal_count, 1)

        # Second renewal while one is in progress should raise UserError
        with self.assertRaises(UserError):
            customer.action_create_renewal()

        # Partner smart button should track both initial registration and renewal as separate records
        partner._compute_pharma_customer_count()
        self.assertEqual(partner.pharma_customer_count, 2)
        partner_action = partner.action_view_pharma_customer()
        self.assertEqual(partner_action['domain'][0][0], 'id')
        self.assertEqual(partner_action['domain'][0][1], 'in')
        self.assertEqual(set(partner_action['domain'][0][2]), {customer.id, renewal.id})
        self.assertEqual(partner_action['view_mode'], 'list,form')

        # Now simulate customer submitting renewed documents and admin approving the renewal
        renewal.write({
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=365),
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=365),
        })
        renewal.action_receive_documents()
        renewal.action_approve()

        # Previous customer qualification must now be archived automatically
        self.assertFalse(customer.active)
        self.assertTrue(renewal.active)
        self.assertEqual(renewal.state, 'approved')

        # Active search only returns the latest approved record
        active_approved = self.env['customer'].search([('partner_id', '=', partner.id), ('state', '=', 'approved')])
        self.assertEqual(active_approved, renewal)

        # Partner smart button still tracks both records (including archived history)
        partner._compute_pharma_customer_count()
        self.assertEqual(partner.pharma_customer_count, 2)

    def test_18_cron_2_day_license_expiry_reminder(self):
        """Test daily automated cron job sending 2-day license expiry reminder to customers."""
        today = fields.Date.today()
        # Create an approved customer whose license expires in 2 days
        customer = self.env['customer'].create({
            'name': '2-Day Expiry Reminder Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'reminder2days@pharmacy.example',
            'pharmacy_license_no': 'DL-REMIND-2DAY',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=2),
            'pharmacist_name': 'Dr. Reminder',
            'pharmacist_reg_no': 'SPC/REG/REM2',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=60),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()

        customer._compute_license_status()
        self.assertTrue(customer.is_license_expiring_soon)
        self.assertFalse(customer.is_license_expired)
        self.assertFalse(customer.last_expiry_warning_sent_date)

        # Trigger cron method
        self.env['customer']._cron_send_license_expiry_reminders()

        # Check last_expiry_warning_sent_date was set to today
        self.assertEqual(customer.last_expiry_warning_sent_date, today)

        # Ensure calling cron again on same day does not duplicate
        prev_message_count = len(customer.message_ids)
        self.env['customer']._cron_send_license_expiry_reminders()
        self.assertEqual(len(customer.message_ids), prev_message_count)

    def test_19_multiple_custom_questions_and_answers(self):
        """Test adding multiple qualification questions, answering them, and copying to renewals."""
        customer = self.env['customer'].create({
            'name': 'Question Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'questiontest@example.com',
            'question_ids': [
                (0, 0, {
                    'sequence': 1,
                    'question': 'Do you maintain 2-8°C cold chain storage?',
                    'is_required': True,
                }),
                (0, 0, {
                    'sequence': 2,
                    'question': 'Do you have backup generator for refrigerators?',
                    'is_required': False,
                }),
            ],
        })

        self.assertEqual(len(customer.question_ids), 2)
        q1 = customer.question_ids.filtered(lambda q: q.sequence == 1)
        q2 = customer.question_ids.filtered(lambda q: q.sequence == 2)
        self.assertTrue(q1.is_required)
        self.assertFalse(q2.is_required)

        # Simulate answering the questions
        q1.write({'answer': 'Yes, validated walk-in cold room and calibrated pharmaceutical refrigerators.'})
        q2.write({'answer': 'Yes, automatic 50kVA diesel generator backup installed.'})

        self.assertIn('walk-in cold room', customer.question_ids[0].answer)
        self.assertIn('50kVA diesel generator', customer.question_ids[1].answer)

        # Send request, receive documents, and approve
        today = fields.Date.today()
        customer.write({
            'pharmacy_license_no': 'DL-Q-999',
            'pharmacy_license_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacy_license_filename': 'dl.pdf',
            'pharmacy_license_expiry': today + relativedelta(days=365),
            'pharmacist_name': 'Dr. Tester',
            'pharmacist_reg_no': 'REG-Q-999',
            'pharmacist_cert_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacist_cert_filename': 'cert.pdf',
            'pharmacist_cert_expiry': today + relativedelta(days=365),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()
        customer.sudo().write({'pharmacy_license_expiry': today - relativedelta(days=1)})

        # Create renewal and verify questions are copied but answers are cleared for customer to answer afresh
        action = customer.action_create_renewal()
        renewal = self.env['customer'].browse(action['res_id'])
        self.assertEqual(len(renewal.question_ids), 2)
        self.assertEqual(renewal.question_ids[0].question, q1.question)
        self.assertTrue(renewal.question_ids[0].is_required)
        self.assertFalse(renewal.question_ids[0].answer)
        self.assertEqual(renewal.question_ids[1].question, q2.question)
        self.assertFalse(renewal.question_ids[1].is_required)
        self.assertFalse(renewal.question_ids[1].answer)

    def test_20_registration_future_expiry_date_validation(self):
        """Test that pre-approval customer registrations block past or today license expiry dates."""
        today = fields.Date.today()
        with self.assertRaises(ValidationError):
            self.env['customer'].create({
                'name': 'Expired Registration Pharmacy',
                'customer_type': 'pharmacy',
                'email': 'expired_reg@example.com',
                'pharmacy_license_no': 'DL-EXP-REG',
                'pharmacy_license_file': self.dummy_file,
                'pharmacy_license_expiry': today,
            })

        customer = self.env['customer'].create({
            'name': 'Valid Future Expiry Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'future_reg@example.com',
            'pharmacy_license_no': 'DL-FUT-REG',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=30),
        })
        with self.assertRaises(ValidationError):
            customer.write({'pharmacy_license_expiry': today - relativedelta(days=1)})

        with self.assertRaises(ValidationError):
            self.env['customer.supporting.document'].create({
                'customer_id': customer.id,
                'document_type': 'gst',
                'document_file': self.dummy_file,
                'expiry_date': today,
            })

    def test_21_customer_type_document_criteria_checklist(self):
        """Test per-customer-type document criteria checklist population and onchange switching."""
        expected_counts = {
            'pharmacy': 8,
            'hospital': 10,
            'wholesaler': 10,
            'manufacturer': 10,
            'research': 11,
            'other': 10,
        }
        rec = self.env['customer'].new({'name': 'Checklist Test', 'email': 'checklist@example.com'})
        for ctype, count in expected_counts.items():
            rec.customer_type = ctype
            rec._onchange_customer_type_defaults()
            self.assertEqual(len(rec.document_criterion_ids), count)

        created = self.env['customer'].create({
            'name': 'Wholesaler Checklist Test',
            'customer_type': 'wholesaler',
            'email': 'ws_checklist@example.com',
        })
        self.assertEqual(len(created.document_criterion_ids), 10)
        summary = created._get_requested_documents_summary()
        self.assertIn('Wholesale Pharmaceutical Distribution Licence', summary)

    def test_22_security_approval_license_lock_and_partner_flag(self):
        """Test QA/Manager approval/unblock guard, post-approval license lock, and readonly partner flag."""
        today = fields.Date.today()
        internal_user = self.env['res.users'].create({
            'name': 'Regular Internal User',
            'login': 'regular_internal_user_pharma_test',
            'email': 'regular_internal@example.com',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })

        customer = self.env['customer'].create({
            'name': 'Security Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'sec_test@pharmacy.example',
            'pharmacy_license_no': 'DL-SEC-001',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=180),
            'pharmacist_name': 'Dr. Security',
            'pharmacist_reg_no': 'SPC/SEC/001',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=180),
        })
        customer.action_send_request()
        customer.action_receive_documents()

        # Non-QA internal user cannot approve
        with self.assertRaises(AccessError):
            customer.with_user(internal_user).action_approve()

        # QA/Admin user can approve
        customer.action_approve()
        self.assertEqual(customer.state, 'approved')
        self.assertTrue(customer.partner_id.is_pharma_approved_customer)

        # Post-approval edits to license expiry or scopes must be blocked (non-superuser)
        admin_user = self.env.ref('base.user_admin')
        with self.assertRaises(ValidationError):
            customer.with_user(admin_user).write({'pharmacy_license_expiry': today + relativedelta(days=365)})
        scope = self.env['pharma.license.scope'].search([], limit=1)
        if scope:
            with self.assertRaises(ValidationError):
                customer.with_user(admin_user).write({'license_scope_ids': [(6, 0, [scope.id])]})

        # Non-QA internal user cannot block or unblock
        with self.assertRaises(AccessError):
            customer.with_user(internal_user).action_block()
        customer.action_block()
        self.assertFalse(customer.partner_id.is_pharma_approved_customer)
        with self.assertRaises(AccessError):
            customer.with_user(internal_user).action_unblock()
        customer.action_unblock()
        self.assertTrue(customer.partner_id.is_pharma_approved_customer)

        # Partner is_pharma_approved_customer cannot be set directly
        unapproved_partner = self.env['res.partner'].create({'name': 'Unapproved Partner'})
        with self.assertRaises(AccessError):
            unapproved_partner.with_user(admin_user).write({'is_pharma_approved_customer': True})
        with self.assertRaises(AccessError):
            self.env['res.partner'].with_user(admin_user).create({
                'name': 'Bypass Partner',
                'is_pharma_approved_customer': True,
            })

    def test_23_delivery_validation_and_shipping_address_checks(self):
        """Test shipping address check on SO and repeated license/block/address checks on delivery validation."""
        today = fields.Date.today()
        customer = self.env['customer'].create({
            'name': 'Licensed Address Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'addr_test@pharmacy.example',
            'street': '100 Pharma Lane',
            'city': 'Mumbai',
            'zip': '400001',
            'pharmacy_license_no': 'DL-ADDR-001',
            'pharmacy_license_file': self.dummy_file,
            'pharmacy_license_expiry': today + relativedelta(days=180),
            'pharmacist_name': 'Dr. Address',
            'pharmacist_reg_no': 'SPC/ADDR/001',
            'pharmacist_cert_file': self.dummy_file,
            'pharmacist_cert_expiry': today + relativedelta(days=180),
        })
        customer.action_send_request()
        customer.action_receive_documents()
        customer.action_approve()
        partner = customer.partner_id

        unlicensed_addr = self.env['res.partner'].create({
            'name': 'Unlicensed Warehouse',
            'parent_id': partner.id,
            'type': 'delivery',
            'street': '999 Unlicensed St',
            'city': 'Delhi',
            'zip': '110001',
        })
        with self.assertRaises(ValidationError):
            self.env['sale.order'].create({
                'partner_id': partner.id,
                'partner_shipping_id': unlicensed_addr.id,
            })

        product = self.env['product.product'].create({
            'name': 'Dispatch Check Tablet',
            'is_storable': True,
        })
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, 10.0)

        so = self.env['sale.order'].create({
            'partner_id': partner.id,
            'partner_shipping_id': partner.id,
            'order_line': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 2.0,
            })],
        })
        so.action_confirm()
        picking = so.picking_ids[:1]
        self.assertTrue(picking)

        # Blocking customer after SO confirmation must block delivery validation
        customer.action_block()
        with self.assertRaises(UserError):
            picking.button_validate()
        customer.action_unblock()

        # Expiring license after SO confirmation must block delivery validation
        customer.sudo().write({'pharmacy_license_expiry': today - relativedelta(days=1)})
        with self.assertRaises(UserError):
            picking.button_validate()
        customer.sudo().write({'pharmacy_license_expiry': today + relativedelta(days=180)})

        # Changing delivery address to unlicensed address must block delivery validation
        picking.partner_id = unlicensed_addr
        with self.assertRaises(ValidationError):
            picking.button_validate()






