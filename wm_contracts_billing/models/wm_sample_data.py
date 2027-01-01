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

from odoo import Command, api, models

FRENCH_PRODUCT_NAMES = {
    'wm_contracts_billing.service_oil_collection': "Collecte et transport d'huiles usagées",
    'wm_contracts_billing.service_hazardous': 'Collecte et traitement de déchets dangereux',
    'wm_contracts_billing.service_monthly_collection': 'Collecte mensuelle des déchets, 3 passages par semaine',
    'wm_contracts_billing.service_monthly_sorting': 'Tri et recyclage mensuels des emballages',
}

GENERATOR_TYPES = {
    'wm_base.partner_garage_ndiambour': 'commercial',
    'wm_base.partner_transport_sine': 'commercial',
    'wm_base.partner_peintures': 'industrial',
    'wm_base.partner_mine_faleme': 'industrial',
    'wm_base.partner_hotel_filaos': 'commercial',
    'wm_base.partner_conserverie': 'industrial',
}


class WmSampleData(models.AbstractModel):
    """Customer terms, service quotations and invoices."""
    _inherit = 'wm.sample.data'

    @api.model
    def _load_billing_samples(self):
        if not self._run_once('billing'):
            return
        self._set_french_names(FRENCH_PRODUCT_NAMES)
        self._ref('wm_collection.user_manager').group_ids += self.env.ref('sales_team.group_sale_manager')
        thirty_days = self.env.ref('account.account_payment_term_30days')
        for xmlid, generator_type in GENERATOR_TYPES.items():
            self._ref(xmlid).write({
                'generator_type': generator_type, 'property_payment_term_id': thirty_days.id})
        self._ref('wm_base.category_used_oil').service_product_id = self._ref('wm_contracts_billing.service_oil_collection')
        for xmlid in ('wm_base.category_solvents', 'wm_base.category_soiled_packaging'):
            self._ref(xmlid).service_product_id = self._ref('wm_contracts_billing.service_hazardous')

        samples = self._as_manager()
        samples._build_invoicing()
        # The garage pays for the collection of its used oil
        order = samples._ref('wm_collection.oil_order_done')
        order.action_create_invoice()
        samples._add_xmlid('wm_contracts_billing.oil_collection_invoice', order.direct_invoice_id).action_post()

    def _build_invoicing(self):
        today = self._today()
        # Overdue: 200,000 F + 36,000 F VAT, due two weeks ago
        overdue = self._add_xmlid('wm_contracts_billing.invoice_overdue', self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self._ref('wm_base.partner_conserverie').id,
            'invoice_date': today - timedelta(days=44),
            'invoice_line_ids': [Command.create({
                'product_id': self._ref('wm_contracts_billing.service_monthly_collection').id,
                'name': 'Collecte mensuelle des déchets, 1 passage par semaine',
                'quantity': 1, 'price_unit': 200000,
            })],
        }))
        overdue.action_post()
        overdue.activity_schedule(
            'mail.mail_activity_data_call', date_deadline=today,
            summary='Relancer le client : facture échue depuis 14 jours',
            user_id=self._ref('wm_collection.user_manager').id)

        # 500,000 F + 90,000 F VAT = 590,000 F, of which 300,000 F is paid
        quote = self._add_xmlid('wm_contracts_billing.service_sale_done', self._create_service_quote('partner_hotel_filaos', 350000, 150000))
        invoice = self._deliver_and_invoice(quote, 'wm_contracts_billing.service_invoice')
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'amount': 300000,
            'payment_date': today,
            'journal_id': self.env['account.journal'].search(
                [('type', '=', 'bank'), ('company_id', '=', self.env.company.id)], limit=1).id,
        }).action_create_payments()

        # Ready to run live: 300,000 F + 54,000 F VAT = 354,000 F
        self._add_xmlid('wm_contracts_billing.service_quote_live', self._create_service_quote('partner_conserverie', 200000, 100000))

    def _create_service_quote(self, partner, collection_price, sorting_price):
        return self.env['sale.order'].create({
            'partner_id': self._ref(f'wm_base.{partner}').id,
            'validity_date': self._today() + timedelta(days=30),
            'order_line': [
                Command.create({'product_id': self._ref('wm_contracts_billing.service_monthly_collection').id,
                                'product_uom_qty': 1, 'price_unit': collection_price}),
                Command.create({'product_id': self._ref('wm_contracts_billing.service_monthly_sorting').id,
                                'product_uom_qty': 1, 'price_unit': sorting_price}),
            ],
        })

    def _deliver_and_invoice(self, sale, invoice_name):
        sale.action_confirm()
        invoice = self._add_xmlid(invoice_name, sale._create_invoices())
        invoice.invoice_date = self._today()
        invoice.action_post()
        return invoice
