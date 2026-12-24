# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestResPartner(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.agent_partner = cls.env['res.partner'].create({
            'name': 'Agent Partner',
            'email': 'agent.partner@example.com',
            'is_agent': True,
        })
        cls.customer_partner = cls.env['res.partner'].create({
            'name': 'Customer Partner',
            'email': 'customer.partner@example.com',
            'agent_id': cls.agent_partner.id,
        })
        cls.other_customer_partner = cls.env['res.partner'].create({
            'name': 'Other Customer Partner',
            'email': 'other.customer.partner@example.com',
            'agent_id': cls.agent_partner.id,
        })

    def test_onchange_agent_clears_customer_links_when_partner_is_no_longer_agent(self):
        self.assertEqual(self.customer_partner.agent_id, self.agent_partner)
        self.assertEqual(self.other_customer_partner.agent_id, self.agent_partner)

        self.agent_partner.is_agent = False
        self.agent_partner._onchange_agent()
        self.customer_partner.invalidate_recordset(['agent_id'])
        self.other_customer_partner.invalidate_recordset(['agent_id'])

        self.assertFalse(self.agent_partner.agent_id)
        self.assertFalse(self.customer_partner.agent_id)
        self.assertFalse(self.other_customer_partner.agent_id)
