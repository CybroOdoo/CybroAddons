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
class TestBillingSamples(TransactionCase):

    def test_invoicing(self):
        invoice, overdue = self.env.ref('wm_contracts_billing.service_invoice'), self.env.ref('wm_contracts_billing.invoice_overdue')
        self.assertEqual((invoice.amount_untaxed, invoice.amount_tax, invoice.amount_total), (500000, 90000, 590000))
        self.assertEqual(invoice.amount_residual, 290000)
        self.assertLess(overdue.invoice_date_due, self.env['wm.sample.data']._today())
        self.assertEqual(overdue.amount_residual, 236000)
        self.assertEqual(self.env.ref('wm_contracts_billing.oil_collection_invoice').amount_untaxed, 63360)
