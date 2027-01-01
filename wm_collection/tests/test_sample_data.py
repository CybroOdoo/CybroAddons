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

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCollectionSamples(TransactionCase):

    def test_company(self):
        company = self.env.ref('base.main_company')
        self.assertEqual(company.currency_id.name, 'XOF')
        self.assertEqual(company.country_id.code, 'SN')
        self.assertEqual(company.chart_template, 'sn')

    def test_used_oil(self):
        order = self.env.ref('wm_collection.oil_order_done')
        self.assertEqual(order.state, 'completed')
        self.assertEqual(order.gate_entry_ids.state, 'accepted')
        self.assertEqual(order.gate_entry_ids.reconciliation_status, 'balanced')

    def test_samples_are_loaded_once(self):
        orders = self.env['wm.collection.order'].search_count([])
        self.env['wm.sample.data']._load_collection_samples()
        self.assertEqual(self.env['wm.collection.order'].search_count([]), orders)

    def test_company_with_other_name_is_kept(self):
        self.env['ir.config_parameter'].search([('key', '=', 'wm_base.sample_data')]).unlink()
        company = self.env.ref('base.main_company')
        company.name = 'Another Operator'
        self.env['wm.sample.data']._prepare_sample_company()
        self.assertEqual(company.name, 'Another Operator')
