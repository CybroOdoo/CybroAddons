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
from odoo.tests import tagged

from .common import FreightDgCase


@tagged('post_install', '-at_install')
class TestDgCustomerDocs(FreightDgCase):

    def test_dangerous_cargo_adds_the_dg_papers_to_the_documents_list(self):
        shipment = self._shipment([(self.paint, 500)], mode='ocean')
        labels = [d['label'] for d in shipment.freight_docs_data['docs']]
        self.assertIn("UN Packaging Certificate", labels)
        self.assertIn("Container Packing Certificate", labels)
        self.assertTrue(any("DG declaration" in label for label in labels))
        html = self.env['ir.actions.report']._render_qweb_html(
            'freight_management_system.report_freight_options', shipment.ids)[0].decode()
        self.assertIn("UN Packaging Certificate", html)

    def test_ordinary_cargo_has_no_dg_papers(self):
        shipment = self._shipment([(self.furniture, 500)])
        labels = [d['label'] for d in (shipment.freight_docs_data or {}).get('docs', [])]
        self.assertNotIn("UN Packaging Certificate", labels)

    def test_container_packing_certificate_is_for_the_sea_only(self):
        road = self._shipment([(self.paint, 500)], mode='ftl')
        labels = [d['label'] for d in road.freight_docs_data['docs']]
        self.assertIn("UN Packaging Certificate", labels)
        self.assertNotIn("Container Packing Certificate", labels)
        self.assertNotIn("Container Packing Certificate", road._freight_missing_customer_docs())
        sea = self._shipment([(self.paint, 500)], mode='ocean')
        self.assertIn("Container Packing Certificate", [d['label'] for d in sea.freight_docs_data['docs']])

    def test_the_sds_and_the_declaration_are_two_items(self):
        shipment = self._shipment([(self.paint, 500)], mode='ocean')
        labels = [d['label'] for d in shipment.freight_docs_data['docs']]
        self.assertIn("Safety Data Sheet (SDS)", labels)
        self.assertTrue(any("DG declaration" in label for label in labels))
