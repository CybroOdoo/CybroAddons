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

from odoo import Command, api, models

FRENCH_PRODUCT_NAMES = {
    'wm_recycling.product_regenerated_oil': 'Huile régénérée pour brûleurs industriels',
    'wm_recycling.product_pet_bales': 'PET clair trié, en balles pressées',
    'wm_recycling.product_hdpe_flakes': 'PEHD trié, en paillettes lavées',
}


class WmSampleData(models.AbstractModel):
    """Used oil treatment and plastic trading."""
    _inherit = 'wm.sample.data'

    @api.model
    def _load_recycling_samples(self):
        if not self._run_once('recycling'):
            return
        self._set_french_names(FRENCH_PRODUCT_NAMES)
        self._ref('wm_collection.user_manager').group_ids += (
            self.env.ref('sales_team.group_sale_manager') + self.env.ref('purchase.group_purchase_manager'))
        thirty_days = self.env.ref('account.account_payment_term_30days')
        for xmlid in ('wm_base.partner_briqueterie', 'wm_base.partner_plasturgie'):
            self._ref(xmlid).property_payment_term_id = thirty_days
        self._ref('wm_base.partner_cooperative').property_supplier_payment_term_id = thirty_days
        samples = self._as_manager()
        samples._build_oil_treatment()
        samples._build_plastic_trading()

    def _build_oil_treatment(self):
        oil = self._ref('wm_collection.product_used_oil')
        regenerated = self._ref('wm_recycling.product_regenerated_oil')
        batch = self._ref('wm_collection.oil_batch_done')

        # Treatment: 950 kg of regenerated oil, 84 kg of sludge, 22 kg evaporated
        recycling = self._add_xmlid('wm_recycling.oil_recycling_done', self.env['recycling.order'].create({
            'waste_batch_id': batch.id,
            'residual_qty': 84,
            'notes': "Décantation, déshydratation à 110 °C et filtration à 10 microns.",
            'line_ids': [Command.create({
                'product_id': regenerated.id, 'uom_id': regenerated.uom_id.id,
                'source_product_id': oil.id, 'expected_qty': 960, 'recovered_qty': 950,
                'sale_price': regenerated.list_price,
                'dest_location_id': self.env.ref('stock.stock_location_stock').id,
            })],
        }))
        recycling.action_confirm()
        recycling.action_start()
        recycling.action_done()

        # The brickworks buys the oil
        sale = self._add_xmlid('wm_recycling.oil_sale_done', self.env['sale.order'].create({
            'partner_id': self._ref('wm_base.partner_briqueterie').id,
            'origin': recycling.name,
            'order_line': [Command.create({
                'product_id': regenerated.id, 'product_uom_qty': 950, 'price_unit': 450,
            })],
        }))
        self._deliver_and_invoice(sale, 'wm_recycling.oil_sale_invoice')

    def _build_plastic_trading(self):
        pet = self._ref('wm_recycling.product_pet_bales')
        purchase = self._add_xmlid('wm_recycling.plastic_purchase_done', self._create_purchase(pet, 5000, 150))
        purchase.button_confirm()
        self._validate_pickings(purchase.picking_ids)
        purchase.action_create_invoice()
        bill = self._add_xmlid('wm_recycling.plastic_vendor_bill', purchase.invoice_ids)
        bill.write({'invoice_date': self._today(), 'ref': 'CJP-2026-318'})
        bill.action_post()

        sale = self._add_xmlid('wm_recycling.plastic_sale_done', self._create_plastic_sale(pet, 4000, 240))
        self._deliver_and_invoice(sale, 'wm_recycling.plastic_sale_invoice')

        # Ready to run live: HDPE flakes
        hdpe = self._ref('wm_recycling.product_hdpe_flakes')
        self._add_xmlid('wm_recycling.plastic_purchase_live', self._create_purchase(hdpe, 3000, 170))
        self._add_xmlid('wm_recycling.plastic_sale_live', self._create_plastic_sale(hdpe, 2500, 260))

    def _create_purchase(self, product, quantity, price):
        return self.env['purchase.order'].create({
            'partner_id': self._ref('wm_base.partner_cooperative').id,
            'payment_term_id': self.env.ref('account.account_payment_term_30days').id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_qty': quantity, 'price_unit': price,
            })],
        })

    def _create_plastic_sale(self, product, quantity, price):
        return self.env['sale.order'].create({
            'partner_id': self._ref('wm_base.partner_plasturgie').id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_uom_qty': quantity, 'price_unit': price,
            })],
        })

    def _deliver_and_invoice(self, sale, invoice_name):
        sale.action_confirm()
        self._validate_pickings(sale.picking_ids)
        invoice = self._add_xmlid(invoice_name, sale._create_invoices())
        invoice.invoice_date = self._today()
        invoice.action_post()
        return invoice
