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

from .common import book_quote


@tagged('post_install', '-at_install')
class TestFreightConsoleLegsUi(HttpCase):
    """The Freight Operations console shows and edits the legs of an intermodal shipment.

    Fails on any template or JS error; walks the Legs, Pricing, Dispatch and Billing steps.
    """

    def test_console_legs(self):
        env = self.env
        env.ref('base.user_admin').password = 'admin'
        Partner = env['res.partner']
        env['res.partner'].search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        Partner.create({'name': 'Console Haulage', 'is_freight_carrier': True, 'is_company': True})
        customer = Partner.create({'name': 'UI Customer', 'is_company': True})
        factory = Partner.create({'name': 'UI Factory', 'city': 'Springfield'})
        port = Partner.create({'name': 'UI Port', 'city': 'Portville'})
        depot = Partner.create({'name': 'UI Depot', 'city': 'Shelbyville'})
        product = env['product.product'].create({
            'name': 'UI Pallets', 'type': 'consu', 'is_storable': False, 'weight': 100, 'volume': 1,
            'categ_id': env.ref('freight_management_system.product_category_cargo_general').id})
        Picking = env['stock.picking']
        shipment = Picking.browse(Picking.freight_console_save(False, {
            'customer_id': customer.id, 'pickup_id': factory.id, 'delivery_id': depot.id, 'mode': 'intermodal',
            'pickup_date': '2027-05-03 08:00:00',
            'cargo': [{'product_id': product.id, 'qty': 1, 'weight': 100, 'volume': 1}],
        }))
        legs = env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl', 'dest_id': port.id},
            {'picking_id': shipment.id, 'mode': 'ocean', 'dest_id': depot.id},
        ])
        # the ocean leg starts and ends in the same place: a warning, not an error
        legs[1].write({'origin_place': 'Rotterdam', 'dest_place': ' rotterdam'})
        legs[0].action_request_quotes()
        legs[0].quote_ids.freight_quote_amount = 700.0
        book_quote(legs[0].quote_ids)
        name = shipment.name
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
            const count = (sel) => document.querySelectorAll(sel).length;
            const step = async (label) => {
                const btn = [...document.querySelectorAll('.o_fc_step')].find((b) => b.textContent.includes(label));
                if (!btn) { throw new Error("No step " + label); }
                btn.click();
                await new Promise((r) => setTimeout(r, 300));
            };
            (async () => {
                // open the shipment from the board
                const rows = () => [...document.querySelectorAll('.o_fc_workrow')];
                for (const tile of document.querySelectorAll('.o_fc_queue')) {
                    tile.click();
                    await new Promise((r) => setTimeout(r, 100));
                    const row = rows().find((r) => r.textContent.includes('%(name)s'));
                    if (row) { row.click(); break; }
                }
                await wait('.o_fc_hero');
                if (count('.o_fc_ichain_leg') !== 2) { throw new Error("Leg chain missing in the header"); }

                await step('Legs');
                await wait('.o_fc_ileg');
                if (count('.o_fc_ileg') !== 2) { throw new Error("Legs step shows " + count('.o_fc_ileg') + " legs"); }
                if (count('.o_fc_ileg .o_fc_same_place') !== 1) { throw new Error("The leg that starts and ends in one place needs a warning"); }

                // add a third leg
                const selects = document.querySelectorAll('.o_fc_inline_form select');
                if (!selects.length) { throw new Error("No add-leg form"); }
                const form = document.querySelector('.o_fc_inline_form').textContent;
                for (const label of ['From', 'To', 'Place', 'Partner']) {
                    if (!form.includes(label)) { throw new Error("Add-leg form lacks " + label); }
                }
                document.querySelector('.o_fc_inline_form .o_fc_leg_save').click();
                const end = Date.now() + 10000;
                while (count('.o_fc_ileg') < 3 && Date.now() < end) { await new Promise((r) => setTimeout(r, 100)); }
                if (count('.o_fc_ileg') !== 3) { throw new Error("Leg was not added"); }

                // a fourth leg is filled in but only saved by moving on: it must not be lost
                await new Promise((r) => setTimeout(r, 600)); // the add-leg form is cleared once the leg is saved
                const start = document.querySelector('.o_fc_inline_form input[type=datetime-local]');
                start.value = '2027-05-10T08:00';
                start.dispatchEvent(new Event('input', { bubbles: true }));
                start.dispatchEvent(new Event('change', { bubbles: true }));
                await new Promise((r) => setTimeout(r, 200));
                const goOn = document.querySelector('.o_fc_actions .btn-primary');
                if (!goOn.textContent.includes('Save leg and continue')) { throw new Error("Continue does not say it saves the leg"); }
                if (!document.querySelector('.o_fc_leg_save')) { throw new Error("No Save button on a leg"); }
                goOn.click();
                await wait('.o_fc_ileg_quotes');
                if (count('.o_fc_ileg_quotes') !== 5) { throw new Error("Pricing shows " + count('.o_fc_ileg_quotes') + " blocks, the fourth leg was lost"); }
                await step('Legs');
                await wait('.o_fc_ileg');
                if (count('.o_fc_ileg') !== 4) { throw new Error("Legs step shows " + count('.o_fc_ileg') + " legs, expected 4"); }
                await step('Pricing');
                await wait('.o_fc_ileg_quotes');
                if (count('.o_fc_ileg_quotes') !== 5) { throw new Error("Pricing step needs one block per leg and one for the whole shipment"); }
                if (!document.querySelector('.o_fc_ileg_quotes .o_fc_quote.o_booked')) { throw new Error("Booked quote not shown"); }

                // choose which carriers to ask for the ocean leg, inside the console
                const block = () => [...document.querySelectorAll('.o_fc_ileg_quotes')].find((b) => b.textContent.includes('Leg 2'));
                const choose = [...block().querySelectorAll('button')].find((b) => b.textContent.includes('Choose carriers'));
                if (!choose) { throw new Error("No Choose carriers button on the leg"); }
                choose.click();
                await wait('.o_fc_picker');
                if (count('.o_fc_picker_section') !== 1) { throw new Error("The picker should list the leg only"); }
                if (count('.o_fc_picker_row') !== 1) { throw new Error("The picker should list the one carrier"); }
                if (!document.querySelector('.o_fc_picker_row input').checked) { throw new Error("An eligible carrier is not pre-ticked"); }
                if (!document.querySelector('.o_fc_picker_row').textContent.includes('Console Haulage')) { throw new Error("Carrier missing"); }
                document.querySelector('.o_fc_picker_foot .btn-primary').click();
                const sent = Date.now() + 10000;
                while ((document.querySelector('.o_fc_picker') || !block().querySelector('.o_fc_quote')) && Date.now() < sent) {
                    await new Promise((r) => setTimeout(r, 100));
                }
                if (document.querySelector('.o_fc_picker')) { throw new Error("The picker did not close"); }
                if (!block().querySelector('.o_fc_quote')) { throw new Error("No quote request after sending"); }

                await step('Dispatch');
                await wait('.o_fc_ileg_dispatch, .o_fc_ileg .o_fc_callout');
                if (count('.o_fc_ileg') !== 4) { throw new Error("Dispatch step needs every leg"); }
                if (!document.querySelector('.o_fc_ileg_move button')) { throw new Error("No button to move the leg"); }

                await step('Billing');
                await wait('.o_fc_table');
                if (!document.body.textContent.includes('Total carrier cost')) { throw new Error("Costs by leg missing"); }
                console.log('test successful');
            })().catch((e) => console.error(e.message));
        """ % {'name': name}
        self.browser_js('/odoo/action-freight_management_system.action_freight_console', code,
                        ready="!!document.querySelector('.o_fc')", login='admin', timeout=120)
