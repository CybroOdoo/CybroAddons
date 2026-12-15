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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
"""Test suite for sale_report_invoice wizard model."""
import io
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class MockResponse:
    """Mock HTTP response object with a stream buffer."""
    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestSaleReportInvoice(TransactionCase):
    """Test cases for sale.report.invoice wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Invoice Report'})
        cls.product = cls.env['product.product'].create({
            'name': 'Invoice Report Product',
            'type': 'consu',
            'lst_price': 150.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 2.0,
                'price_unit': 150.0,
            })],
        })

    def test_get_data_statuses(self):
        """Test _get_data returns expected structure for various statuses."""
        for status in ['open', 'paid', 'both']:
            wizard = self.env['sale.report.invoice'].create({
                'customer_ids': [(4, self.partner.id)],
                'status': status,
            })
            data = wizard._get_data()
            self.assertIn('form', data)
            self.assertEqual(data.get('status'), status)

    def test_get_data_with_filters(self):
        """Test _get_data with various combinations of dates and company filters."""
        today = self.env.cr.now().date() if hasattr(self.env.cr, 'now') else self.order.date_order.date()
        for from_d, to_d, comp in [
            (today, today, [self.env.company.id]),
            (False, today, [self.env.company.id]),
            (today, False, [self.env.company.id]),
            (today, today, False),
            (False, False, [self.env.company.id]),
            (False, today, False),
            (today, False, False),
        ]:
            vals = {'customer_ids': [(4, self.partner.id)]}
            if from_d:
                vals['from_date'] = from_d
            if to_d:
                vals['to_date'] = to_d
            if comp:
                vals['company_ids'] = [(6, 0, comp)]
            wiz = self.env['sale.report.invoice'].create(vals)
            data = wiz._get_data()
            self.assertIn('form', data)


    def test_action_get_invoice_report(self):
        """Test action_get_invoice_report returns ir.actions.report."""
        wizard = self.env['sale.report.invoice'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        action = wizard.with_context(discard_logo_check=True).action_get_invoice_report()
        self.assertEqual(action.get('type'), 'ir.actions.report')

    def test_action_get_excel_invoice_report(self):
        """Test action_get_excel_invoice_report returns xlsx report action."""
        wizard = self.env['sale.report.invoice'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        excel_action = wizard.action_get_excel_invoice_report()
        self.assertEqual(excel_action.get('type'), 'ir.actions.report')
        self.assertEqual(excel_action.get('report_type'), 'xlsx')

    def test_get_xlsx_report(self):
        """Test xlsx binary report generation."""
        wizard = self.env['sale.report.invoice'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        datas = wizard._get_data()
        mock_response = MockResponse()
        wizard.get_xlsx_report(datas, mock_response)
        self.assertGreater(len(mock_response.stream.getvalue()), 0)

    def test_get_data(self):
        """Direct test case for SaleReportInvoice._get_data."""
        return self.test_get_data_statuses()

    def test__get_data(self):
        """Alias test case for SaleReportInvoice._get_data."""
        return self.test_get_data_statuses()
