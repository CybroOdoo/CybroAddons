# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
# ######################################################################
import logging
import re

from odoo.tests.common import HttpCase, TransactionCase, tagged

_logger = logging.getLogger(__name__)


class TestAdultDaycare(TransactionCase):

    def setUp(self):
        super().setUp()
        _logger.info("Setting up adult_daycare_center test data")
        # 1. Setup Partner
        self.partner = self.env['res.partner'].create({
            'name': 'Test Senior',
            'is_adult_member': True,
        })

        # 2. Setup Lead Request
        self.lead = self.env['crm.lead'].create({
            'name': 'Daycare Inquiry',
            'partner_id': self.partner.id,
            'medicare': 123456,
            'medicaid': 654321,
            'transportation': 'public_transport',
            'special_diet': 'yes',
            'diet_detail': 'Low sugar',
            'physician_name': 'Dr. Smith',
            'dentist_name': 'Dr. Jones',
        })

        # 3. Setup Activity & Product
        self.activity_type = self.env['activity.type'].create({
            'name': 'Yoga'
        })
        self.product_template = self.env['product.template'].create({
            'name': 'Yoga Class',
            'is_adult_activity': True,
            'list_price': 50.0,
        })
        # Product template automatically creates product.product
        self.product = self.env['product.product'].search([
            ('product_tmpl_id', '=', self.product_template.id)
        ], limit=1)

        # 4. Assign Activity to Partner
        self.daycare_activity = self.env['daycare.activities'].create({
            'activity_id': self.activity_type.id,
            'product_id': self.product_template.id,
            'res_partner_id': self.partner.id,
            'time_in': 9.0,
            'time_out': 11.0,
        })

    def test_01_crm_lead_update_adult_info(self):
        """ Test if crm.lead updates the corresponding res.partner correctly """
        _logger.info("started up adult_daycare_center test_01_crm_lead_update_adult_info")

        self.lead.action_updt_adult_info()

        # Verify partner fields are updated
        self.assertEqual(self.partner.medicare_no, 123456, "Medicare number was not synced correctly")
        self.assertEqual(self.partner.medicaid_no, 654321, "Medicaid number was not synced correctly")
        self.assertEqual(self.partner.transportation, 'public_transport', "Transportation was not synced correctly")
        self.assertEqual(self.partner.special_diet, 'yes', "Special diet was not synced correctly")
        self.assertEqual(self.partner.diet_detail, 'Low sugar', "Diet details were not synced correctly")
        self.assertEqual(self.partner.physician_name, 'Dr. Smith', "Physician was not synced correctly")
        self.assertEqual(self.partner.dentist_name, 'Dr. Jones', "Dentist was not synced correctly")
        self.assertTrue(self.partner.is_customer, "is_customer should be True")
        self.assertTrue(self.partner.is_adult_member, "is_adult_member should be True")
        _logger.info("Completed up adult_daycare_center test_01_crm_lead_update_adult_info")


    def test_02_res_partner_onchange_is_adult_member(self):
        """ Test the onchange method for is_adult_member on res.partner """
        _logger.info("Started up adult_daycare_center test_02_res_partner_onchange_is_adult_member")
        partner2 = self.env['res.partner'].create({
            'name': 'Another Senior'
        })

        # Simulate onchange to True
        partner2.is_adult_member = True
        partner2._onchange_is_adult_member()
        self.assertTrue(partner2.is_customer, "is_customer should be True when is_adult_member is True")

        # Simulate onchange to False
        partner2.is_adult_member = False
        partner2._onchange_is_adult_member()
        self.assertFalse(partner2.is_customer, "is_customer should be False when is_adult_member is False")
        _logger.info("Completed up adult_daycare_center test_02_res_partner_onchange_is_adult_member")


    def test_03_sale_order_onchange_adult_person_id(self):
        """ Test if selecting an adult_person_id populates the sale order lines """
        _logger.info("Started up adult_daycare_center test_03_sale_order_onchange_adult_person_id")

        sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
        })

        # Assign the adult person which should trigger the onchange
        sale_order.adult_person_id = self.partner.id
        sale_order._onchange_adult_person_id()

        # Verify order lines are populated correctly from the daycare_activities_ids
        self.assertEqual(len(sale_order.order_line), 1, "There should be exactly 1 order line created")
        self.assertEqual(sale_order.order_line[0].product_id.id, self.product.id,
                         "The order line product should match the daycare activity product")
        self.assertEqual(sale_order.order_line[0].product_uom_qty, 1.0, "The generated order line quantity should be 1")
        _logger.info("Completed up adult_daycare_center test_03_sale_order_onchange_adult_person_id")


@tagged('post_install', '-at_install')
class TestAdultDaycareController(HttpCase):

    def test_01_form_page_renders(self):
        """ The public assessment request form is reachable """
        response = self.url_open('/assessment_request')
        self.assertEqual(response.status_code, 200)
        self.assertIn('csrf_token', response.text)

    def test_02_success_page_without_submission(self):
        """ The success page redirects to the form when nothing was submitted """
        response = self.url_open('/assessment_request/success',
                                 allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers['Location'].endswith('/assessment_request'))

    def test_03_submit_creates_lead(self):
        """ Submitting the form creates a lead and shows the success page """
        form = self.url_open('/assessment_request')
        token = re.search(r'name="csrf_token" value="([^"]+)"', form.text).group(1)
        response = self.url_open('/assessment_request/submit', data={
            'csrf_token': token,
            'subject': 'Test Assessment Request',
            'applicant_name': 'Test Applicant',
            'arrive_time': '09:30',
            'departure_time': '16:00',
        })
        self.assertEqual(response.status_code, 200)
        lead = self.env['crm.lead'].search(
            [('name', '=', 'Test Assessment Request')], limit=1)
        self.assertTrue(lead, "A lead should be created from the form")
        self.assertEqual(lead.arrival_time, 9.5)
        self.assertEqual(lead.departure_time, 16.0)
