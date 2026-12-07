# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestStockRequestCount(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def test_get_values_to_write(self):
        """Test getting values to write for stock request count wizard"""
        wizard = self.env['stock.request.count'].create({
            'inventory_date': fields.Date.today(),
        })
        values = wizard._get_values_to_write()
        self.assertIsInstance(values, dict)
        self.assertTrue(values.get('created_custom_barcode', False))
        self.assertTrue(values.get('inventory_quantity_set', False))
