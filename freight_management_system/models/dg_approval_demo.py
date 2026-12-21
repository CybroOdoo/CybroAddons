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
import base64
from datetime import timedelta

from odoo import api, fields, models

from .freight_dg_paper import SHIPMENT_PAPERS


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _freight_dg_demo_papers_approved(self, shipment):
        """The papers of a demo shipment that is shown approved: a file for each, approved by the system."""
        pdf = base64.b64encode(b'%PDF-1.4\n%demo paper\n').decode()
        for move in shipment._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous'):
            for paper in shipment._freight_dg_line_papers(move):
                filename, data = paper._file()
                if not data:
                    vals = ({'freight_sds_attachment': pdf, 'freight_sds_filename': 'demo_sds.pdf'} if paper.kind == 'sds'
                            else {SHIPMENT_PAPERS[paper.kind][0]: pdf, SHIPMENT_PAPERS[paper.kind][1]: f'demo_{paper.kind}.pdf'})
                    (move if paper.kind == 'sds' else shipment).write(vals)
                paper.action_approve()

    @api.model
    def _freight_dg_load_demo(self):
        """Dangerous goods shipments in every review state (created once, through the console's own code)."""
        ref = self.env.ref
        if ref('freight_management_system.demo_dg_shipment_pending', raise_if_not_found=False):
            return True
        today = fields.Date.context_today(self)
        pickup = (today + timedelta(days=12)).strftime('%Y-%m-%d 08:00:00')
        site = lambda name: ref(f'freight_management_system.demo_site_{name}')  # noqa: E731
        com = lambda name: ref(f'freight_management_system.demo_dg_{name}')  # noqa: E731

        def make(key, customer, origin, destination, mode, lines):
            shipment = self.browse(self.freight_console_save(False, {
                'customer_id': ref(f'freight_management_system.demo_customer_{customer}').id,
                'pickup_id': site(origin).id, 'delivery_id': site(destination).id,
                'mode': mode, 'pickup_date': pickup,
                'cargo': [{'product_id': (c.product_id if c._name == 'freight.commodity' else c).id, 'qty': qty, 'weight': kg, 'volume': m3}
                          for c, qty, kg, m3 in lines],
            }))
            self.env['ir.model.data']._update_xmlids([{
                'xml_id': f'freight_management_system.demo_dg_shipment_{key}', 'record': shipment, 'noupdate': True}])
            return shipment

        # 1. waiting for the Document Verifier
        make('pending', 'madras_chem', 'chennai_plant', 'bengaluru', 'ftl', [(com('paint'), 20, 4000, 5)])

        # 2. approved, carrier rate selected for the customer (it is booked once they accept): a carrier of class 8
        approved = make('approved', 'madras_chem', 'chennai_plant', 'bengaluru', 'ftl', [(com('acid'), 30, 3600, 6)])
        self._freight_dg_demo_papers_approved(approved)
        approved.action_freight_dg_approve()
        self.freight_console_add_quote(approved.id, ref('freight_management_system.demo_carrier_chem').id, 52000, 2)
        approved.freight_quote_ids[:1].action_freight_select()

        # 3. rejected: the salesperson has to correct it (the cargo is open again)
        rejected = make('rejected', 'pacific', 'chennai_port', 'abudhabi', 'air', [(com('battery'), 12, 960, 3.6)])
        rejected._freight_lock_cargo()
        rejected._freight_cargo_moves().action_freight_dg_reject(
            "The safety data sheet does not state the state of charge: add it and the packing instruction.")

        # 4. mixed cargo: only the dangerous part waits
        make('mixed', 'alpine', 'chennai_plant', 'bengaluru', 'ftl', [
            (ref('freight_management_system.product_cargo_machinery'), 4, 1200, 6), (com('ipa'), 2, 1800, 2.4)])

        # 5. two classes that may not travel together: the compatibility check blocks loading them together
        make('incompatible', 'kerala_spices', 'chennai_port', 'jebel_ali', 'ocean', [
            (com('paint'), 10, 2000, 2.5), (com('hypochlorite'), 20, 1000, 1.6)])

        # 6. limited quantity, approved
        limited = make('limited', 'nordic', 'chennai_plant', 'bengaluru', 'ftl', [(com('aerosol'), 100, 3000, 10)])
        self._freight_dg_demo_papers_approved(limited)
        limited.action_freight_dg_approve()
        return True
