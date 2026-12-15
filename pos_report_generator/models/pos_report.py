# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Vyshnav PP (odoo@cybrosys.com)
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
from datetime import datetime, time

from odoo import api, fields, models
from odoo.tools import SQL

try:
    from odoo.tools.misc import xlsxwriter
except ImportError:
    import xlsxwriter


class PosReportGenerator(models.Model):
    """Generate Point of Sale reports."""
    _name = "pos.report"
    _description = "Point of Sale Report"

    date_from = fields.Datetime(help="Start of the report period")
    date_to = fields.Datetime(help="End of the report period")
    report_type = fields.Selection([
                                    ('report_by_order', 'Report by Order'),
                                    ('report_by_order_detail',
                                     'Report by Order Detail'),
                                    ('report_by_product', 'Report by Product'),
                                    ('report_by_categories',
                                     'Report by Category'),
                                    ('report_by_salesman',
                                     'Report by Salesperson'),
                                    ('report_by_payment',
                                        'Report by Payment')],
                                   help='Select the report',
                                   default='report_by_order')

    @api.model
    def get_pos_report(self, option):
        """
        Generate a Point of Sale (POS) report based on the specified option.
        """
        report_values = self.env['pos.report'].search([('id', '=', option)])
        data = {
            'report_type': report_values.report_type,
            'report_type_name': dict(report_values._fields['report_type'].selection).get(report_values.report_type),
            'model': self,
        }
        if report_values.date_from:
            data.update({
                'date_from': report_values.date_from,
            })
        if report_values.date_to:
            data.update({
                'date_to': report_values.date_to,
            })
        filters = self.get_filter(option)
        report_values = self._get_report_values(data)
        lines = report_values.get('POS')
        main_line = report_values.get('pos_main')
        return {
            'name': "PoS Orders",
            'type': 'ir.actions.client',
            'tag': 'pos_r',
            'orders': data,
            'filters': filters,
            'report_lines': lines,
            'report_main_line': main_line,
        }

    def get_filter(self, option):
        """
        Get filter data for the specified report option and return it as a
        dictionary.
        """
        data = self.get_filter_data(option)
        filters = {}
        if data.get('report_type') == 'report_by_order':
            filters['report_type'] = 'Report by Order'
        elif data.get('report_type') == 'report_by_order_detail':
            filters['report_type'] = 'Report by Order Detail'
        elif data.get('report_type') == 'report_by_product':
            filters['report_type'] = 'Report by Product'
        elif data.get('report_type') == 'report_by_categories':
            filters['report_type'] = 'Report by Category'
        elif data.get('report_type') == 'report_by_salesman':
            filters['report_type'] = 'Report by Salesperson'
        elif data.get('report_type') == 'report_by_payment':
            filters['report_type'] = 'Report by Payment'
        else:
            filters['report_type'] = 'Report by Order'
        return filters

    def get_filter_data(self, option):
        """
        Retrieve filter data for the specified report option and return it as a
        dictionary.
        """
        report = self.env['pos.report'].search([('id', '=', option)])
        return {'report_type': report.report_type}

    def _get_date_condition(self, data, alias):
        """
        Return the SQL condition limiting the orders of ``alias`` to the
        selected period. Both the start and the end day are included.
        """
        column = SQL.identifier(alias, 'date_order')
        conditions = [SQL("TRUE")]
        if data.get('date_from'):
            conditions.append(SQL("%s >= %s", column, datetime.combine(
                data['date_from'].date(), time.min)))
        if data.get('date_to'):
            conditions.append(SQL("%s <= %s", column, datetime.combine(
                data['date_to'].date(), time.max)))
        return SQL(" AND ").join(conditions)

    def _get_report_sub_lines(self, data):
        """
        Get the report lines for the selected report type and date range.
        """
        report_type = data.get('report_type')
        where = self._get_date_condition(data, 'l')
        if report_type == 'report_by_order':
            query = SQL("""
                SELECT l.name, l.date_order, l.partner_id, l.amount_total,
                    l.general_customer_note, l.user_id, res_partner.name,
                    l.name AS shop, pos_session.name AS session,
                    res_users.partner_id AS user_partner,
                    SUM(pos_order_line.qty), l.id AS id,
                    (SELECT res_partner.name AS salesman FROM res_partner
                     WHERE res_partner.id = res_users.partner_id)
                FROM pos_order AS l
                LEFT JOIN pos_session ON l.session_id = pos_session.id
                LEFT JOIN res_partner ON l.partner_id = res_partner.id
                LEFT JOIN res_users ON l.user_id = res_users.id
                LEFT JOIN pos_order_line ON l.id = pos_order_line.order_id
                WHERE %s
                GROUP BY l.user_id, res_users.partner_id, res_partner.name,
                    l.partner_id, l.date_order, pos_session.name,
                    l.session_id, l.name, l.amount_total,
                    l.general_customer_note, l.id
            """, where)
        elif report_type == 'report_by_order_detail':
            query = SQL("""
                SELECT l.name, l.date_order, l.partner_id, l.amount_total,
                    l.general_customer_note, l.user_id, res_partner.name,
                    l.name AS shop, pos_session.name AS session,
                    res_users.partner_id AS user_partner,
                    SUM(pos_order_line.qty), pos_order_line.full_product_name,
                    pos_order_line.price_unit, pos_order_line.price_subtotal,
                    pos_order_line.price_subtotal_incl,
                    pos_order_line.product_id, product_product.default_code,
                    (SELECT res_partner.name AS salesman FROM res_partner
                     WHERE res_partner.id = res_users.partner_id)
                FROM pos_order AS l
                LEFT JOIN pos_session ON l.session_id = pos_session.id
                LEFT JOIN res_partner ON l.partner_id = res_partner.id
                LEFT JOIN res_users ON l.user_id = res_users.id
                LEFT JOIN pos_order_line ON l.id = pos_order_line.order_id
                LEFT JOIN product_product
                    ON pos_order_line.product_id = product_product.id
                WHERE %s
                GROUP BY l.user_id, res_users.partner_id, res_partner.name,
                    l.partner_id, l.date_order, pos_session.name,
                    l.session_id, l.name, l.amount_total,
                    l.general_customer_note, pos_order_line.full_product_name,
                    pos_order_line.price_unit, pos_order_line.price_subtotal,
                    pos_order_line.price_subtotal_incl,
                    pos_order_line.product_id, product_product.default_code
            """, where)
        elif report_type == 'report_by_product':
            query = SQL("""
                SELECT SUM(pos_order_line.qty) AS qty,
                    pos_order_line.full_product_name,
                    pos_order_line.price_unit, product_product.default_code,
                    COALESCE(
                        product_category.name->>'en_US',
                        product_category.name->>'en_GB',
                        product_category.name->>'en_IN',
                        ''
                    ) AS name,
                    SUM(pos_order_line.price_subtotal) AS amount_total,
                    SUM(pos_order_line.price_subtotal_incl) AS total_incl
                FROM pos_order AS l
                JOIN pos_order_line ON l.id = pos_order_line.order_id
                LEFT JOIN product_product
                    ON pos_order_line.product_id = product_product.id
                LEFT JOIN product_template
                    ON product_product.product_tmpl_id = product_template.id
                LEFT JOIN product_category
                    ON product_category.id = product_template.categ_id
                WHERE %s
                GROUP BY pos_order_line.full_product_name,
                    pos_order_line.price_unit, pos_order_line.product_id,
                    product_product.default_code, product_category.name
            """, where)
        elif report_type == 'report_by_categories':
            query = SQL("""
                SELECT product_category.name->>'en_US' AS name,
                    SUM(line.qty) AS qty,
                    SUM(line.price_subtotal) AS amount_total,
                    SUM(line.price_subtotal_incl) AS total_incl
                FROM pos_order_line AS line
                JOIN pos_order AS l ON line.order_id = l.id
                LEFT JOIN product_product
                    ON line.product_id = product_product.id
                LEFT JOIN product_template
                    ON product_product.product_tmpl_id = product_template.id
                LEFT JOIN product_category
                    ON product_category.id = product_template.categ_id
                WHERE %s
                GROUP BY product_category.name
            """, where)
        elif report_type == 'report_by_salesman':
            query = SQL("""
                SELECT res_partner.name, SUM(pos_order_line.qty) AS qty,
                    SUM(pos_order_line.price_subtotal) AS amount,
                    COUNT(DISTINCT l.id) AS order
                FROM pos_order AS l
                LEFT JOIN res_users ON l.user_id = res_users.id
                LEFT JOIN res_partner ON res_users.partner_id = res_partner.id
                LEFT JOIN pos_order_line ON l.id = pos_order_line.order_id
                WHERE %s
                GROUP BY res_partner.name
            """, where)
        elif report_type == 'report_by_payment':
            query = SQL("""
                SELECT pos_payment_method.name->>'en_US' AS name,
                    SUM(pos_payment.amount) AS amount_total,
                    pos_session.name AS session,
                    pos_config.name->>'en_US' AS config
                FROM pos_order AS l
                LEFT JOIN pos_payment ON l.id = pos_payment.pos_order_id
                LEFT JOIN pos_payment_method
                    ON pos_payment.payment_method_id = pos_payment_method.id
                LEFT JOIN pos_session ON l.session_id = pos_session.id
                LEFT JOIN pos_config ON pos_session.config_id = pos_config.id
                WHERE %s
                GROUP BY pos_payment_method.name, pos_session.name,
                    pos_config.name
                ORDER BY pos_session.name, pos_payment_method.name
            """, where)
        else:
            return []
        self.env.cr.execute(query)
        return [self.env.cr.dictfetchall()]

    def _get_report_total_value(self, data):
        """ Get the total value for the specified report type. """
        report_type = data.get('report_type')
        where = self._get_date_condition(data, 'l')
        if report_type == 'report_by_order':
            query = SQL("""
                SELECT COUNT(l.id) AS order, SUM(l.amount_total) AS amount
                FROM pos_order AS l
                WHERE %s
            """, where)
        elif report_type == 'report_by_order_detail':
            query = SQL("""
                SELECT COUNT(line.id) AS order,
                    SUM(line.price_subtotal) AS total,
                    SUM(line.price_subtotal_incl)
                FROM pos_order_line AS line
                JOIN pos_order AS l ON line.order_id = l.id
                WHERE %s
            """, where)
        elif report_type == 'report_by_product':
            query = SQL("""
                SELECT COUNT(line.product_id) AS order,
                    SUM(line.price_subtotal) AS amount
                FROM pos_order_line AS line
                JOIN pos_order AS l ON line.order_id = l.id
                WHERE %s
            """, where)
        else:
            return False
        self.env.cr.execute(query)
        return [self.env.cr.dictfetchall()]

    def _get_report_values(self, data):
        """ Get report values based on the provided data """
        report_sub_lines = self._get_report_sub_lines(data)
        report_res_total = self._get_report_total_value(data)
        if data.get('report_type') == 'report_by_order':
            report_res_total = report_res_total[0]
        return {
            'doc_ids': self.ids,
            'docs': data['model'],
            'POS': report_sub_lines[0] if report_sub_lines else [],
            'pos_main': report_res_total,
        }

    def get_pos_xlsx_report(self, data, response, report_data):
        """
        Generate an Excel report based on the provided data
        and write it to the response.
        """
        report_data_main = json.loads(report_data)
        output = io.BytesIO()
        filters = json.loads(data)

        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet()

        head = workbook.add_format({
            'align': 'center',
            'bold': True,
            'font_size': 20
        })

        heading = workbook.add_format({
            'align': 'center',
            'bold': True,
            'font_size': 10,
            'border': 2,
            'border_color': 'black'
        })

        txt_l = workbook.add_format({
            'font_size': 10,
            'border': 1,
            'bold': True
        })

        # Helper method to safely get values
        def get_value(value):
            if isinstance(value, dict):
                return next(iter(value.values()), '')
            return value if value is not None else ''

        # Report title
        sheet.merge_range(
            'A2:H3',
            'Point of Sale Report',
            head
        )

        report_type = filters.get('report_type')

        # Report by Order
        if report_type == 'report_by_order':
            sheet.merge_range(
                'B5:D5',
                'Report Type: ' + str(filters.get('report_type_name') or ''),
                txt_l
            )

            headers = [
                'PoS', 'Order', 'Order Date', 'Customer',
                'Salesperson', 'Total Qty', 'Total Amount', 'Note'
            ]

            for col, header in enumerate(headers):
                sheet.write(6, col, header, heading)
                sheet.set_column(col, col, 15)

            row = 6

            for rec_data in report_data_main:
                row += 1

                values = [
                    rec_data.get('shop'),
                    rec_data.get('session'),
                    rec_data.get('date_order'),
                    rec_data.get('name'),
                    rec_data.get('salesman'),
                    rec_data.get('sum'),
                    rec_data.get('amount_total'),
                    rec_data.get('general_customer_note')
                ]

                for col, value in enumerate(values):
                    sheet.write(row, col, get_value(value), txt_l)

        # Report by Order Details
        elif report_type == 'report_by_order_detail':
            sheet.merge_range(
                'B5:D5',
                'Report Type: ' + str(filters.get('report_type_name') or ''),
                txt_l
            )

            headers = [
                'PoS', 'Order', 'Order Date', 'Customer',
                'Salesperson', 'Product Code', 'Product Name',
                'Unit Price', 'Qty', 'Subtotal',
                'Subtotal (Tax Incl.)'
            ]

            for col, header in enumerate(headers):
                sheet.write(6, col, header, heading)
                sheet.set_column(col, col, 15)

            row = 6

            for rec_data in report_data_main:
                row += 1

                values = [
                    rec_data.get('shop'),
                    rec_data.get('session'),
                    rec_data.get('date_order'),
                    rec_data.get('name'),
                    rec_data.get('salesman'),
                    rec_data.get('default_code'),
                    rec_data.get('full_product_name'),
                    rec_data.get('price_unit'),
                    rec_data.get('sum'),
                    rec_data.get('price_subtotal'),
                    rec_data.get('price_subtotal_incl')
                ]

                for col, value in enumerate(values):
                    sheet.write(row, col, get_value(value), txt_l)

        # Report by Product
        elif report_type == 'report_by_product':
            sheet.merge_range(
                'B5:D5',
                'Report Type: ' + str(filters.get('report_type_name') or ''),
                txt_l
            )

            headers = [
                'Category', 'Product Code', 'Product Name',
                'Qty', 'Total Amount', 'Total Amount (Tax Incl.)'
            ]

            for col, header in enumerate(headers):
                sheet.write(6, col, header, heading)
                sheet.set_column(col, col, 15)

            row = 6

            for rec_data in report_data_main:
                row += 1

                values = [
                    rec_data.get('name'),
                    rec_data.get('default_code'),
                    rec_data.get('full_product_name'),
                    rec_data.get('qty'),
                    rec_data.get('amount_total'),
                    rec_data.get('total_incl')
                ]

                for col, value in enumerate(values):
                    sheet.write(row, col, get_value(value), txt_l)

        # Report by Categories
        elif report_type == 'report_by_categories':
            sheet.merge_range(
                'B5:D5',
                'Report Type: ' + str(filters.get('report_type_name') or ''),
                txt_l
            )

            headers = [
                'Category', 'Qty', 'Total Amount', 'Total Amount (Tax Incl.)'
            ]

            for col, header in enumerate(headers):
                sheet.write(6, col, header, heading)
                sheet.set_column(col, col, 15)

            row = 6

            for rec_data in report_data_main:
                row += 1

                values = [
                    rec_data.get('name'),
                    rec_data.get('qty'),
                    rec_data.get('amount_total'),
                    rec_data.get('total_incl')
                ]

                for col, value in enumerate(values):
                    sheet.write(row, col, get_value(value), txt_l)

        # Report by Salesperson
        elif report_type == 'report_by_salesman':
            sheet.merge_range(
                'B5:D5',
                'Report Type: ' + str(filters.get('report_type_name') or ''),
                txt_l
            )

            headers = [
                'Salesperson', 'Total Orders', 'Total Qty', 'Total Amount'
            ]

            for col, header in enumerate(headers):
                sheet.write(6, col, header, heading)
                sheet.set_column(col, col, 15)

            row = 6

            for rec_data in report_data_main:
                row += 1

                values = [
                    rec_data.get('name'),
                    rec_data.get('order'),
                    rec_data.get('qty'),
                    rec_data.get('amount')
                ]

                for col, value in enumerate(values):
                    sheet.write(row, col, get_value(value), txt_l)

        # Report by Payment
        elif report_type == 'report_by_payment':
            sheet.merge_range(
                'B5:D5',
                'Report Type: ' + str(filters.get('report_type_name') or ''),
                txt_l
            )

            headers = [
                'Point of Sale', 'PoS Session', 'Payment', 'Total Amount'
            ]

            for col, header in enumerate(headers):
                sheet.write(6, col, header, heading)
                sheet.set_column(col, col, 15)

            row = 6

            for rec_data in report_data_main:
                row += 1

                name_data = rec_data.get('name', '')

                if isinstance(name_data, dict):
                    name = next(iter(name_data.values()), '')
                else:
                    name = name_data or ''

                sheet.write(
                    row, 0,
                    get_value(rec_data.get('config')),
                    txt_l
                )

                sheet.write(
                    row, 1,
                    get_value(rec_data.get('session')),
                    txt_l
                )

                sheet.write(row, 2, name, txt_l)

                sheet.write(
                    row, 3,
                    get_value(rec_data.get('sum', 0)),
                    txt_l
                )

        # Finalize workbook
        workbook.close()
        output.seek(0)

        response.stream.write(output.read())
        output.close()

