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
import io
import json
from types import SimpleNamespace

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestExportStockInfoXls(TransactionCase):
    """Test cases for the Export Product Stock in Excel wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search([], limit=1)
        if not cls.warehouse:
            cls.warehouse = cls.env['stock.warehouse'].create({
                'name': 'Test Warehouse',
                'code': 'TWH',
            })
        cls.category = cls.env['product.category'].create({
            'name': 'Test Stock Category',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Test Stock Product',
            'default_code': 'TSP-001',
            'categ_id': cls.category.id,
            'is_storable': True,
            'standard_price': 25.0,
        })

    def test_export_xls_action(self):
        """Test that export_xls returns the expected stock_xlsx report action."""
        wizard = self.env['stock.xls.report'].create({
            'warehouse_ids': [(6, 0, [self.warehouse.id])],
            'category_ids': [(6, 0, [self.category.id])],
        })
        action = wizard.export_xls()
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertEqual(action['report_type'], 'stock_xlsx')
        self.assertEqual(action['data']['model'], 'stock.xls.report')
        self.assertEqual(action['data']['output_format'], 'xlsx')
        options = json.loads(action['data']['options'])
        self.assertEqual(options['warehouse'], [self.warehouse.id])
        self.assertEqual(options['category'], [self.category.id])

    def test_get_warehouse_and_lines(self):
        """Test get_warehouse and get_lines with and without category filter."""
        wizard = self.env['stock.xls.report'].create({
            'warehouse_ids': [(6, 0, [self.warehouse.id])],
            'category_ids': [(6, 0, [self.category.id])],
        })
        wh_names, wh_ids = wizard.get_warehouse(wizard)
        self.assertEqual(wh_names, [self.warehouse.name])
        self.assertEqual(wh_ids, [self.warehouse.id])

        lines = wizard.get_lines(wizard.category_ids, self.warehouse.id)
        self.assertTrue(any(line['sku'] == 'TSP-001' for line in lines))

        wizard_all = self.env['stock.xls.report'].create({
            'warehouse_ids': [(6, 0, [self.warehouse.id])],
        })
        all_lines = wizard_all.get_lines(wizard_all.category_ids, self.warehouse.id)
        self.assertTrue(len(all_lines) >= len(lines))

    def test_get_xlsx_report(self):
        """Test XLSX generation writes valid workbook bytes to response stream."""
        wizard = self.env['stock.xls.report'].create({
            'warehouse_ids': [(6, 0, [self.warehouse.id])],
            'category_ids': [(6, 0, [self.category.id])],
        })
        options = {
            'ids': wizard.ids,
            'model': 'stock.xls.report',
            'warehouse': [self.warehouse.id],
            'category': [self.category.id],
        }
        response = SimpleNamespace(stream=io.BytesIO())
        wizard.get_xlsx_report(options, response)
        data = response.stream.getvalue()
        self.assertTrue(len(data) > 0)
        self.assertTrue(data.startswith(b'PK'))

