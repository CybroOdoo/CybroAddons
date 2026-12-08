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

from odoo import api, fields, models

try:
    from odoo.tools.misc import xlsxwriter
except ImportError:
    import xlsxwriter

REPORT_TYPE_LABELS = {
    'report_by_order': 'Report By Order',
    'report_by_order_detail': 'Report By Order Detail',
    'report_by_product': 'Report By Product',
    'report_by_categories': 'Report By Categories',
    'report_by_salesperson': 'Report By Sales Person',
    'report_by_state': 'Report By State',
}

SALE_STATE_LABELS = {
    'draft': 'Quotation',
    'sent': 'Quotation Sent',
    'sale': 'Sales Order',
    'done': 'Locked',
    'cancel': 'Cancelled',
}

# Layout of every XLSX report: sheet title, first column, then one
# (header label, row key) pair per column. A key written as 'name:translate'
# is a translatable value, and 'state:state' is an order state.
XLSX_LAYOUTS = {
    'report_by_order': ('Report By Order', 0, [
        ('Sale', 'number'), ('Date Order', 'date_order'),
        ('Customer', 'customer'), ('Sales Person', 'sales_man'),
        ('Total Qty', 'sum'), ('Amount Total', 'amount_total')]),
    'report_by_order_detail': ('Report By Order Details', 0, [
        ('Sale', 'number'), ('Date Order', 'date_order'),
        ('Customer', 'customer'), ('Company', 'company'),
        ('Sales Person', 'salesman'), ('Product Name', 'product:translate'),
        ('Product Code', 'default_code'), ('Quantity', 'product_uom_qty'),
        ('Price Subtotal', 'price_subtotal'),
        ('Amount Total', 'amount_total')]),
    'report_by_product': ('Report By Products', 0, [
        ('Product', 'product:translate'), ('Category', 'category'),
        ('Product Code', 'default_code'), ('Quantity', 'product_uom_qty'),
        ('Amount Total', 'amount_total')]),
    'report_by_categories': ('Report By Categories', 1, [
        ('Category', 'name'), ('Qty', 'qty'),
        ('Amount Total', 'amount_total')]),
    'report_by_salesperson': ('Report By Salesperson', 0, [
        ('Sales Person', 'name'), ('Total Order', 'order'),
        ('Total Qty', 'qty'), ('Total Amount', 'amount')]),
    'report_by_state': ('Report By State', 0, [
        ('State', 'state:state'), ('Total Count', 'count'),
        ('Quantity', 'qty'), ('Amount', 'amount')]),
}


class SalesReport(models.TransientModel):
    """Wizard model for generating dynamic sales reports.
    Methods:
        sale_report : Generate a sales report based on the provided option.
        get_filter : Format the filter data of the selected option and
        return a dictionary of filters to apply to the sales report.
        get_filter_data : Retrieve the filter data of the selected option.
        _get_report_sub_lines : Generate the rows of a sales report based
        on the report type and date range.
        _get_report_total_value : Retrieve the total values of a report
        based on the report type and date range.
        get_sale_xlsx_report : Generate a sales report in XLSX format based
        on the specified filters.
    """
    _name = "sales.report"
    _description = "Generate Sales Report"

    date_from = fields.Datetime(string="Start Date",
                                help="The starting date for the report")
    date_to = fields.Datetime(string="End Date",
                              help="The ending date for the report")
    report_type = fields.Selection([
        ('report_by_order', 'Report By Order'),
        ('report_by_order_detail', 'Report By Order Detail'),
        ('report_by_product', 'Report By Product'),
        ('report_by_categories', 'Report By Categories'),
        ('report_by_salesperson', 'Report By Sales Person'),
        ('report_by_state', 'Report By State')],
        default='report_by_order',
        help="Select the type of report to generate")

    @api.model
    def sale_report(self, option):
        """Generate a sales report based on the provided option."""
        report_values = self.env['sales.report'].browse(option[0])
        data = {
            'report_type': report_values.report_type,
            'model': self,
        }
        if report_values.date_from:
            data['date_from'] = report_values.date_from
        if report_values.date_to:
            data['date_to'] = report_values.date_to
        values = self._get_report_values(data)
        return {
            'name': "Sales Orders",
            'type': 'ir.actions.client',
            'tag': 'sales_report',
            'orders': data,
            'filters': self.get_filter(
                option, report_values.date_from, report_values.date_to),
            'report_lines': values.get('SALE'),
            'report_main_line': values.get('sale_main'),
        }

    def get_filter(self, option, date_from, date_to):
        """Format the filter data of the selected option and return a
        dictionary of filters to apply to the sales report."""
        data = self.get_filter_data(option)
        filters = {
            'report_type': REPORT_TYPE_LABELS.get(
                data.get('report_type'), 'report_by_order'),
        }
        if date_from:
            filters['date_from'] = date_from.strftime('%Y-%m-%d')
        if date_to:
            filters['date_to'] = date_to.strftime('%Y-%m-%d')
        return filters

    def get_filter_data(self, option):
        """Retrieve the filter data of the selected sales report record."""
        report = self.env['sales.report'].browse(option[0])
        return {'report_type': report.report_type}

    def _get_translated_value(self, value):
        """Return the value in the language of the user. Translated fields
        read through raw SQL come back as a dictionary of languages."""
        if isinstance(value, dict):
            lang = self.env.lang or 'en_US'
            return value.get(lang) or (next(iter(value.values()))
                                       if value else '')
        return value

    def _clean_translated_dict(self, records):
        """Replace the translated values of the records by a single text."""
        for rec in records:
            for key, val in list(rec.items()):
                rec[key] = self._get_translated_value(val)
        return records

    @staticmethod
    def _get_date_clause(data, order_alias):
        """Return the SQL conditions and the parameters of the date filter.

        :param data: report data holding the optional date_from / date_to.
        :param order_alias: alias of the sale_order table in the query.
        """
        clause = ""
        params = []
        if data.get('date_from'):
            clause += " AND " + order_alias + ".date_order >= %s "
            params.append(data['date_from'])
        if data.get('date_to'):
            clause += " AND " + order_alias + ".date_order <= %s "
            params.append(data['date_to'])
        return clause, params

    def _get_report_sub_lines(self, data):
        """Generate the rows of a sales report based on the report type and
        the date range of the data."""
        report_type = data.get('report_type')
        report_sub_lines = []
        if report_type == 'report_by_order':
            query = """SELECT so.id, so.name AS number, so.date_order,
                        so.partner_id, so.amount_total, so.user_id,
                        res_partner.name AS customer,
                        res_users.partner_id AS user_partner,
                        sum(sale_order_line.product_uom_qty),
                        (SELECT res_partner.name AS sales_man
                           FROM res_partner
                          WHERE res_partner.id = res_users.partner_id)
                     FROM sale_order AS so
                     INNER JOIN res_partner ON so.partner_id = res_partner.id
                     INNER JOIN res_users ON so.user_id = res_users.id
                     INNER JOIN sale_order_line
                             ON so.id = sale_order_line.order_id
                     WHERE so.company_id = %s """
            group_by = """ GROUP BY so.user_id, res_users.partner_id,
                         res_partner.name, so.partner_id, so.date_order,
                         so.name, so.amount_total, so.id"""
            alias = 'so'
        elif report_type == 'report_by_order_detail':
            query = """SELECT so.id, so.name AS number, so.date_order,
                        res_partner.name AS customer, rc.name AS company,
                        product_template.name AS product,
                        product_product.default_code,
                        so_line.product_uom_qty, so_line.price_subtotal,
                        so.amount_total, so.partner_id, so.user_id,
                        ru.id AS salesman_id,
                        res_partner_salesman.name AS salesman
                     FROM sale_order AS so
                     JOIN sale_order_line AS so_line
                       ON so.id = so_line.order_id
                     JOIN product_product
                       ON so_line.product_id = product_product.id
                     JOIN product_template
                       ON product_product.product_tmpl_id = product_template.id
                     JOIN res_partner ON so.partner_id = res_partner.id
                     JOIN res_users ON so.user_id = res_users.id
                     JOIN res_company AS rc ON so.company_id = rc.id
                     JOIN res_users AS ru ON so.user_id = ru.id
                     JOIN res_partner AS res_partner_salesman
                       ON res_users.partner_id = res_partner_salesman.id
                     WHERE so.company_id = %s """
            group_by = """ GROUP BY so.id, so.name, so.user_id, so.date_order,
                         res_partner.name, rc.name, product_template.name,
                         product_product.default_code,
                         so_line.product_uom_qty, so_line.price_subtotal,
                         so.amount_total, so.partner_id, ru.id,
                         res_users.partner_id, res_partner_salesman.name
                         ORDER BY so.id ASC"""
            alias = 'so'
        elif report_type == 'report_by_product':
            query = """SELECT so.id, so.date_order,
                        product_template.name AS product,
                        product_category.name AS category,
                        product_product.default_code,
                        so_line.product_uom_qty,
                        so.amount_total, so.name AS number
                     FROM sale_order AS so
                     INNER JOIN sale_order_line AS so_line
                             ON so.id = so_line.order_id
                     INNER JOIN product_product
                             ON so_line.product_id = product_product.id
                     INNER JOIN product_template
                             ON product_product.product_tmpl_id
                                = product_template.id
                     INNER JOIN product_category
                             ON product_category.id = product_template.categ_id
                     WHERE so.company_id = %s """
            group_by = """ GROUP BY so.id, so.date_order,
                         product_template.name, product_category.name,
                         product_product.default_code,
                         so_line.product_uom_qty"""
            alias = 'so'
        elif report_type == 'report_by_categories':
            query = """SELECT product_category.name,
                        sum(so_line.product_uom_qty) AS qty,
                        sum(so_line.price_subtotal) AS amount_total
                     FROM sale_order_line AS so_line
                     INNER JOIN product_product
                             ON so_line.product_id = product_product.id
                     INNER JOIN product_template
                             ON product_product.product_tmpl_id
                                = product_template.id
                     INNER JOIN product_category
                             ON product_category.id = product_template.categ_id
                     INNER JOIN sale_order
                             ON so_line.order_id = sale_order.id
                     WHERE sale_order.company_id = %s """
            group_by = " GROUP BY product_category.name"
            alias = 'sale_order'
        elif report_type == 'report_by_salesperson':
            query = """SELECT res_partner.name,
                        sum(sale_order_line.product_uom_qty) AS qty,
                        sum(sale_order_line.price_subtotal) AS amount,
                        count(so.id) AS order
                     FROM sale_order AS so
                     INNER JOIN res_users ON so.user_id = res_users.id
                     INNER JOIN res_partner
                             ON res_users.partner_id = res_partner.id
                     INNER JOIN sale_order_line
                             ON so.id = sale_order_line.order_id
                     WHERE so.company_id = %s """
            group_by = " GROUP BY res_partner.name"
            alias = 'so'
        elif report_type == 'report_by_state':
            query = """SELECT so.state, count(so.id),
                        sum(sale_order_line.product_uom_qty) AS qty,
                        sum(sale_order_line.price_subtotal) AS amount
                     FROM sale_order AS so
                     INNER JOIN sale_order_line
                             ON so.id = sale_order_line.order_id
                     WHERE so.company_id = %s """
            group_by = " GROUP BY so.state"
            alias = 'so'
        else:
            return report_sub_lines
        date_clause, date_params = self._get_date_clause(data, alias)
        self.env.cr.execute(
            query + date_clause + group_by,
            [self.env.company.id] + date_params)
        report_sub_lines.append(
            self._clean_translated_dict(self.env.cr.dictfetchall()))
        return report_sub_lines

    def _get_report_total_value(self, data):
        """Retrieve the totals of a report based on the report type. Totals
        use the same company and date filters as the rows of the report."""
        report_type = data.get('report_type')
        if report_type == 'report_by_order':
            query = """SELECT count(so.id) AS order,
                              COALESCE(sum(so.amount_total), 0) AS amount
                         FROM sale_order AS so
                        WHERE so.company_id = %s """
        elif report_type == 'report_by_order_detail':
            query = """SELECT count(so_line.id) AS order,
                              COALESCE(sum(so_line.price_subtotal), 0)
                              AS total
                         FROM sale_order_line AS so_line
                         JOIN sale_order AS so ON so.id = so_line.order_id
                        WHERE so.company_id = %s
                          AND so_line.product_id IS NOT NULL """
        elif report_type == 'report_by_product':
            query = """SELECT count(so_line.product_id) AS order,
                              COALESCE(sum(so_line.price_subtotal), 0)
                              AS amount
                         FROM sale_order_line AS so_line
                         JOIN sale_order AS so ON so.id = so_line.order_id
                        WHERE so.company_id = %s """
        else:
            return False
        date_clause, date_params = self._get_date_clause(data, 'so')
        self.env.cr.execute(
            query + date_clause, [self.env.company.id] + date_params)
        return [self.env.cr.dictfetchall()]

    def _get_report_values(self, data):
        """Generate a dictionary of report values based on the input
        data dictionary."""
        sub_lines = self._get_report_sub_lines(data)
        if data.get('report_type'):
            report_res = sub_lines[0] if sub_lines else []
        else:
            report_res = sub_lines
        report_res_total = self._get_report_total_value(data)
        if data.get('report_type') == 'report_by_order':
            report_res_total = report_res_total[0]
        return {
            'doc_ids': self.ids,
            'docs': data['model'],
            'SALE': report_res,
            'sale_main': report_res_total,
        }

    def get_sale_xlsx_report(self, data, response, report_data, dfrm_data):
        """Generate a sales report in XLSX format based on the specified
        filters."""
        rows = json.loads(report_data)
        filters = json.loads(data)
        dates = json.loads(dfrm_data).get('filters')
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet()
        head = workbook.add_format(
            {'align': 'center', 'bold': True, 'font_size': 20})
        heading = workbook.add_format(
            {'align': 'center', 'bold': True, 'font_size': 10,
             'border': 2, 'border_color': 'black'})
        txt_l = workbook.add_format(
            {'align': 'center', 'font_size': 10, 'border': 1, 'bold': True})
        sheet.merge_range('A2:H3', 'Sales Report', head)
        layout = XLSX_LAYOUTS.get(filters.get('report_type'))
        if rows and layout:
            title, first_col, columns = layout
            sheet.merge_range('B5:D5', title, txt_l)
            if filters.get('date_from'):
                sheet.write('A6', 'FROM DATE :', txt_l)
                sheet.write('B6', dates.get('date_from'), txt_l)
            if filters.get('date_to'):
                sheet.write('C6', 'TO DATE :', txt_l)
                sheet.write('D6', dates.get('date_to'), txt_l)
            sheet.set_column(first_col, first_col + len(columns) + 1, 15)
            for index, (label, _key) in enumerate(columns):
                sheet.write(6, first_col + index, label, heading)
            for row, rec in enumerate(rows, start=7):
                for index, (_label, key) in enumerate(columns):
                    key, _sep, kind = key.partition(':')
                    value = rec[key]
                    if kind == 'translate':
                        value = self._get_translated_value(value)
                    elif kind == 'state':
                        value = SALE_STATE_LABELS.get(value, value)
                    sheet.write(row, first_col + index, value, txt_l)
        workbook.close()
        output.seek(0)
        response.stream.write(output.read())
        output.close()
