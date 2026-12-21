# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestQuoteSectionsUi(HttpCase):
    """The Carrier Quotes tab of the shipment form groups the quotes under a header row per section."""

    def test_quotes_tab_has_a_header_per_section(self):
        env = self.env
        env.ref('base.user_admin').password = 'admin'
        Partner = env['res.partner']
        Partner.search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        carrier = Partner.create({'name': 'Header Haulage', 'is_freight_carrier': True, 'is_company': True})
        customer = Partner.create({'name': 'Header Customer', 'is_company': True})
        factory = Partner.create({'name': 'Header Factory', 'city': 'Springfield'})
        port = Partner.create({'name': 'Header Port', 'city': 'Portville'})
        depot = Partner.create({'name': 'Header Depot', 'city': 'Shelbyville'})
        product = env['product.product'].create({
            'name': 'Header Pallets', 'type': 'consu', 'is_storable': False, 'weight': 100, 'volume': 1,
            'categ_id': env.ref('freight_management_system.product_category_cargo_general').id})
        Picking = env['stock.picking']
        shipment = Picking.browse(Picking.freight_console_save(False, {
            'customer_id': customer.id, 'pickup_id': factory.id, 'delivery_id': depot.id, 'mode': 'intermodal',
            'pickup_date': '2027-05-03 08:00:00',
            'cargo': [{'product_id': product.id, 'qty': 1, 'weight': 100, 'volume': 1}]}))
        legs = env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': depot.id}])
        shipment._freight_request_quotes(legs[1], carrier)
        shipment._freight_request_quotes(legs[0], carrier)
        shipment._freight_request_quotes(carriers=carrier)
        code = """
            const wait = async (sel, ms = 15000) => {
                const end = Date.now() + ms;
                while (Date.now() < end) {
                    const el = document.querySelector(sel);
                    if (el) { return el; }
                    await new Promise((r) => setTimeout(r, 100));
                }
                throw new Error("Not found: " + sel);
            };
            (async () => {
                await wait('.o_notebook');
                const tabs = [...document.querySelectorAll('.o_notebook .nav-link')];
                const tab = tabs.find((t) => t.getAttribute('name') === 'quotes' || t.textContent.includes('Carrier Quotes'));
                if (!tab) { throw new Error("No quotes tab among: " + tabs.map((t) => t.textContent.trim() + '[' + t.getAttribute('name') + ']').join(', ')); }
                tab.click();
                await wait('.o_fq_section');
                const heads = [...document.querySelectorAll('tr.o_fq_section')].map((tr) => tr.textContent);
                if (heads.length !== 3) { throw new Error("Expected 3 section headers, got " + heads.length + ": " + heads.join(' | ')); }
                if (!heads[0].includes('Whole shipment') || !heads[0].includes('Intermodal')) { throw new Error("First header: " + heads[0]); }
                if (!heads[1].includes('Leg 1') || !heads[1].includes('Truck FTL')) { throw new Error("Second header: " + heads[1]); }
                if (!heads[2].includes('Leg 2') || !heads[2].includes('Ocean')) { throw new Error("Third header: " + heads[2]); }
                const rows = [...document.querySelectorAll('.o_field_widget[name="freight_quote_ids"] tbody tr')];
                const kinds = rows.filter((tr) => tr.classList.contains('o_fq_section') || tr.classList.contains('o_data_row'));
                if (!kinds[0].classList.contains('o_fq_section')) { throw new Error("A header must come before the first quote"); }
                if (kinds.filter((tr) => tr.classList.contains('o_data_row')).length !== 3) { throw new Error("The three quotes must still show"); }
                console.log('test successful');
            })().catch((e) => console.error(e.message));
        """
        self.browser_js('/odoo/action-freight_management_system.action_freight_shipments/%s' % shipment.id, code,
                        ready="!!document.querySelector('.o_form_view')", login='admin', timeout=120)
