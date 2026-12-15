# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Vyshnav P P  (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
################################################################################
import io
import json
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import TestPoSCommon

REPORT_TYPES = {
    'report_by_order': 'Report by Order',
    'report_by_order_detail': 'Report by Order Detail',
    'report_by_product': 'Report by Product',
    'report_by_categories': 'Report by Category',
    'report_by_salesman': 'Report by Salesperson',
    'report_by_payment': 'Report by Payment',
}


class _FakeResponse:
    """Minimal stand-in for the HTTP response the XLSX writer streams to."""

    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestPosReport(TestPoSCommon):
    """Test the pos.report model: filters, every report type and XLSX."""

    def setUp(self):
        super().setUp()
        self.config = self.basic_config
        self.open_new_session()
        self.partner = self.env['res.partner'].create({
            'name': 'Report Customer',
        })
        self.product = self.create_product(
            'Report Product', self.categ_basic, 150)
        self.product.default_code = 'RP-001'
        self.order = self.env['pos.order'].create({
            'session_id': self.pos_session.id,
            'partner_id': self.partner.id,
            'general_customer_note': 'Report note',
            'lines': [Command.create({
                'name': 'OL/0001',
                'product_id': self.product.id,
                'full_product_name': 'Report Product',
                'price_unit': 150,
                'discount': 0,
                'qty': 2.0,
                'price_subtotal': 300,
                'price_subtotal_incl': 300,
            })],
            'amount_total': 300.0,
            'amount_tax': 0.0,
            'amount_paid': 300.0,
            'amount_return': 0.0,
        })
        self.env['pos.payment'].create({
            'pos_order_id': self.order.id,
            'payment_method_id': self.cash_pm1.id,
            'amount': 300.0,
        })
        now = fields.Datetime.now()
        self.date_from = now - timedelta(days=1)
        self.date_to = now + timedelta(days=1)
        self.report_model = self.env['pos.report']

    def _create_report(self, report_type, dated=True):
        vals = {'report_type': report_type}
        if dated:
            vals.update(date_from=self.date_from, date_to=self.date_to)
        return self.report_model.create(vals)

    def _get_lines(self, report_type, dated=True):
        report = self._create_report(report_type, dated=dated)
        # The report reads with raw SQL: write pending ORM changes first.
        self.env.flush_all()
        return self.report_model.get_pos_report(report.id)

    def test_create_and_write(self):
        """Creating and updating a report keeps the given values."""
        report = self.report_model.create({})
        self.assertEqual(report.report_type, 'report_by_order')
        report.write({
            'report_type': 'report_by_payment',
            'date_from': self.date_from,
        })
        self.assertEqual(report.report_type, 'report_by_payment')
        self.assertEqual(report.date_from, self.date_from)

    def test_get_filter(self):
        """Each report type is returned with its readable label."""
        for report_type, label in REPORT_TYPES.items():
            report = self._create_report(report_type)
            self.assertEqual(self.report_model.get_filter_data(report.id),
                             {'report_type': report_type})
            self.assertEqual(self.report_model.get_filter(report.id),
                             {'report_type': label})
        report = self._create_report(False)
        self.assertEqual(self.report_model.get_filter(report.id),
                         {'report_type': 'Report by Order'})

    def test_get_pos_report_action(self):
        """The report returns a client action carrying data and filters."""
        report = self._create_report('report_by_order')
        result = self.report_model.get_pos_report(report.id)
        self.assertEqual(result['type'], 'ir.actions.client')
        self.assertEqual(result['tag'], 'pos_r')
        self.assertEqual(result['name'], 'PoS Orders')
        self.assertEqual(result['orders']['report_type'], 'report_by_order')
        self.assertEqual(result['orders']['report_type_name'],
                         'Report by Order')
        self.assertEqual(result['orders']['date_from'], self.date_from)
        self.assertEqual(result['orders']['date_to'], self.date_to)
        self.assertEqual(result['filters'],
                         {'report_type': 'Report by Order'})

    def test_report_by_order(self):
        """The order report lists the order with its customer and totals."""
        result = self._get_lines('report_by_order')
        line = next(rec for rec in result['report_lines']
                    if rec['shop'] == self.order.name)
        self.assertEqual(line['name'], self.partner.name)
        self.assertEqual(line['session'], self.pos_session.name)
        self.assertEqual(line['amount_total'], 300.0)
        self.assertEqual(line['sum'], 2.0)
        self.assertEqual(line['general_customer_note'], 'Report note')
        self.assertEqual(line['salesman'], self.order.user_id.partner_id.name)
        self.assertGreaterEqual(result['report_main_line'][0]['order'], 1)

    def test_report_by_order_detail(self):
        """The order detail report lists each order line."""
        result = self._get_lines('report_by_order_detail')
        line = next(rec for rec in result['report_lines']
                    if rec['default_code'] == 'RP-001')
        self.assertEqual(line['full_product_name'], 'Report Product')
        self.assertEqual(line['price_unit'], 150.0)
        self.assertEqual(line['sum'], 2.0)
        self.assertEqual(line['price_subtotal'], 300.0)
        self.assertEqual(line['price_subtotal_incl'], 300.0)
        self.assertGreaterEqual(result['report_main_line'][0][0]['order'], 1)

    def test_report_by_product(self):
        """The product report groups quantities per product."""
        result = self._get_lines('report_by_product')
        line = next(rec for rec in result['report_lines']
                    if rec['default_code'] == 'RP-001')
        self.assertEqual(line['full_product_name'], 'Report Product')
        self.assertEqual(line['qty'], 2.0)
        self.assertEqual(line['amount_total'], 300.0)
        self.assertEqual(line['total_incl'], 300.0)
        self.assertGreaterEqual(result['report_main_line'][0][0]['order'], 1)

    def test_report_by_categories(self):
        """The category report returns grouped quantities and amounts."""
        result = self._get_lines('report_by_categories')
        self.assertTrue(result['report_lines'])
        for line in result['report_lines']:
            self.assertEqual(set(line),
                             {'name', 'qty', 'amount_total', 'total_incl'})
        line = next(rec for rec in result['report_lines']
                    if rec['name'] == self.categ_basic.name)
        self.assertGreaterEqual(line['qty'], 2.0)
        self.assertGreaterEqual(line['amount_total'], 300.0)
        self.assertFalse(result['report_main_line'])

    def test_report_by_salesman(self):
        """The salesperson report totals the orders of each user."""
        result = self._get_lines('report_by_salesman')
        line = next(rec for rec in result['report_lines']
                    if rec['name'] == self.order.user_id.partner_id.name)
        self.assertGreaterEqual(line['order'], 1)
        self.assertGreaterEqual(line['qty'], 2.0)
        self.assertGreaterEqual(line['amount'], 300.0)

    def test_report_by_payment(self):
        """The payment report totals the amount per payment method."""
        result = self._get_lines('report_by_payment')
        line = next(rec for rec in result['report_lines']
                    if rec['session'] == self.pos_session.name
                    and rec['name'] == self.cash_pm1.name)
        self.assertEqual(line['amount_total'], 300.0)
        self.assertEqual(line['config'], self.config.name)

    def test_end_day_is_included(self):
        """A one-day period covers the whole day, up to midnight."""
        today = fields.Datetime.to_datetime(fields.Date.today())
        for report_type in REPORT_TYPES:
            report = self.report_model.create({
                'report_type': report_type,
                'date_from': today,
                'date_to': today,
            })
            self.env.flush_all()
            result = self.report_model.get_pos_report(report.id)
            self.assertTrue(result['report_lines'], report_type)

    def test_period_without_orders(self):
        """Lines and totals only count orders inside the period."""
        future = fields.Datetime.now() + timedelta(days=30)
        for report_type in REPORT_TYPES:
            report = self.report_model.create({
                'report_type': report_type,
                'date_from': future,
                'date_to': future,
            })
            self.env.flush_all()
            result = self.report_model.get_pos_report(report.id)
            lines = [line for line in result['report_lines']
                     if line.get('amount_total') or line.get('amount')]
            self.assertFalse(lines, report_type)
        report = self._create_report('report_by_order')
        report.write({'date_from': future, 'date_to': future})
        self.env.flush_all()
        totals = self.report_model.get_pos_report(report.id)
        self.assertEqual(totals['report_main_line'][0]['order'], 0)

    def test_reports_without_dates(self):
        """Every report runs without a date range."""
        for report_type in REPORT_TYPES:
            result = self._get_lines(report_type, dated=False)
            self.assertNotIn('date_from', result['orders'])
            self.assertNotIn('date_to', result['orders'])
            self.assertTrue(result['report_lines'])

    def test_report_without_type(self):
        """A report without a type returns no lines."""
        result = self._get_lines(False)
        self.assertEqual(result['report_lines'], [])
        self.assertFalse(result['report_main_line'])

    def test_xlsx_report_for_every_type(self):
        """The XLSX export writes a workbook for every report type."""
        for report_type in REPORT_TYPES:
            result = self._get_lines(report_type)
            options = dict(result['orders'], model=False)
            response = _FakeResponse()
            self.report_model.get_pos_xlsx_report(
                json.dumps(options, default=str), response,
                json.dumps(result['report_lines'], default=str))
            content = response.stream.getvalue()
            self.assertTrue(content.startswith(b'PK'), report_type)

    def test_xlsx_report_translated_values(self):
        """Translated (dict) and empty values are written as plain text."""
        options = {'report_type': 'report_by_payment',
                   'report_type_name': 'Report by Payment'}
        lines = [
            {'name': {'en_US': 'Cash'}, 'session': 'POS/001',
             'config': {'en_US': 'Shop'}, 'sum': 10.0},
            {'name': 'Bank', 'session': None, 'config': 'Shop'},
        ]
        response = _FakeResponse()
        self.report_model.get_pos_xlsx_report(
            json.dumps(options), response, json.dumps(lines))
        self.assertTrue(response.stream.getvalue().startswith(b'PK'))
