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
class TestRecyclingSamples(TransactionCase):

    def test_used_oil_treatment(self):
        recycling = self.env.ref('wm_recycling.oil_recycling_done')
        self.assertEqual(self.env.ref('wm_collection.oil_batch_done').status, 'recycled')
        self.assertEqual(recycling.state, 'done')
        self.assertAlmostEqual(
            recycling.total_recovered_qty + recycling.residual_qty + recycling.unaccounted_loss_qty, 1056)
        self.assertEqual(self.env.ref('wm_recycling.oil_sale_invoice').amount_untaxed, 427500)
        self.assertEqual(self.env.ref('wm_recycling.product_regenerated_oil').qty_available, 0)

    def test_plastic_margin(self):
        sale = self.env.ref('wm_recycling.plastic_sale_done')
        self.assertEqual(sale.margin, 360000)
        self.assertAlmostEqual(sale.margin_percent, 0.375)
        self.assertEqual(self.env.ref('wm_recycling.product_pet_bales').qty_available, 1000)
