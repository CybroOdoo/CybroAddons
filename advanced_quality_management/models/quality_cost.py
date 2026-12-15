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
from odoo import models, fields, api
from odoo.exceptions import UserError
from datetime import date, timedelta


class QualityCost(models.Model):
    _name = 'quality.cost'
    _description = 'Cost of Quality'
    _order = 'date desc, id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New',
                       help='Unique reference sequence for the Cost of Quality calculation block.')
    product_id = fields.Many2one('product.product',
                                 help='Product associated with these quality costs.')
    vendor_id = fields.Many2one(
        'res.partner',
        help='Vendor associated with the quality costs (e.g. for external failures or vendor returns).'
    )
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order',
                                    help='Manufacturing order that triggered the quality costs.')
    date = fields.Date(default=fields.Date.context_today, required=True,
                       help='The recording date of these quality costs.')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True,
                                 help='The company under which these quality costs are recorded.')

    prevention_ids = fields.One2many('quality.cost.prevention', 'quality_cost_id', string='Prevention Costs',
                                     help='Individual items/actions spent to prevent quality issues.')
    appraisal_ids = fields.One2many('quality.cost.appraisal', 'quality_cost_id', string='Appraisal Costs',
                                    help='Individual items/actions spent to inspect and test products.')
    internal_failure_ids = fields.One2many(
        'quality.cost.internal.failure', 'quality_cost_id',
        string='Internal Failure Costs',
        help='Individual costs incurred from failures detected internally before shipment.'
    )
    external_failure_ids = fields.One2many(
        'quality.cost.external.failure', 'quality_cost_id',
        string='External Failure Costs',
        help='Individual costs incurred from failures detected by customers after shipment.'
    )

    prevention_cost = fields.Float(compute='_compute_costs', store=True,
                                   help='Cumulative amount spent on preventing quality issues.')
    appraisal_cost = fields.Float(compute='_compute_costs', store=True,
                                  help='Cumulative amount spent on auditing, inspecting, and testing.')
    internal_failure_cost = fields.Float(compute='_compute_costs', store=True,
                                         help='Cumulative amount spent on scrap, rework, and internal failures.')
    external_failure_cost = fields.Float(compute='_compute_costs', store=True,
                                         help='Cumulative amount spent on warranty claims, returns, and support.')
    total_coq = fields.Float(
        string='Total Cost of Quality', compute='_compute_costs', store=True,
        help='Grand total of all quality-related costs (Prevention + Appraisal + Internal + External).'
    )
    prevention_cost_name = fields.Char(compute='_compute_prevention_cost_name',
                                       store=True, help='Name summary of associated prevention costs.')

    alert_sent = fields.Boolean(default=False,
                                help='Indicates if the high Cost of Quality notification email was already sent.')

    @api.depends('prevention_ids.name')
    def _compute_prevention_cost_name(self):
        """
        Compute a comma-separated list of prevention cost names linked to this CoQ record.
        """
        for record in self:
            names = record.prevention_ids.filtered(lambda p: p.name).mapped('name')
            record.prevention_cost_name = ', '.join(names) if names else ''

    @api.depends('prevention_ids.cost_amount', 'appraisal_ids.total_cost',
                 'internal_failure_ids.total_cost', 'external_failure_ids.total_cost')
    def _compute_costs(self):
        """
        Sum up costs from prevention, appraisal, internal failure, and external failure records,
        and update the corresponding fields and the total CoQ amount.
        """
        for record in self:
            prev = sum(record.prevention_ids.mapped('cost_amount'))
            appr = sum(record.appraisal_ids.mapped('total_cost'))
            int_fail = sum(record.internal_failure_ids.mapped('total_cost'))
            ext_fail = sum(record.external_failure_ids.mapped('total_cost'))
            record.update({
                'prevention_cost': prev,
                'appraisal_cost': appr,
                'internal_failure_cost': int_fail,
                'external_failure_cost': ext_fail,
                'total_coq': prev + appr + int_fail + ext_fail,
            })

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create quality cost records. Generates a unique sequence name for each record.
        """
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('quality.cost.seq') or 'New'
        records = super().create(vals_list)
        records._check_threshold_alert()
        return records

    def write(self, vals):
        """
        Write to quality cost records and check if the total cost exceeds the configured threshold.
        """
        res = super().write(vals)
        self._check_threshold_alert()
        return res

    def _notify_lines_changed(self):
        """
        Called by the cost line models after create/write. Reading total_coq
        triggers the recompute of the stored totals, then the threshold alert
        is evaluated on the up-to-date amount.
        """
        self.exists()._check_threshold_alert()

    def _check_threshold_alert(self):
        """
        Check if the total cost of quality exceeds the configured threshold limit and send an
        alert email to quality managers if the threshold has been crossed.
        """
        for record in self:
            if record.alert_sent:
                continue
            threshold = self.env['ir.config_parameter'].sudo().get_str(
                'advanced_quality_management.coq_alert_threshold', 5000.0)
            try:
                threshold = float(threshold)
            except ValueError:
                threshold = 5000.0

            if record.total_coq > threshold:
                # Send email
                group_mgr = self.env.ref(
                    'advanced_quality_management.group_quality_manager',
                    raise_if_not_found=False
                )
                template = self.env.ref('advanced_quality_management.mail_template_coq_threshold',
                                        raise_if_not_found=False)
                emails = [user.email_formatted for user in group_mgr.user_ids if user.email] if group_mgr else []
                if template and emails:
                    template.with_context(threshold=threshold).send_mail(
                        record.id, email_values={'email_to': ','.join(emails)})
                    record.sudo().alert_sent = True

    @api.model
    def _find_or_create_quality_cost(self, product=False, vendor=False, production=False,
                                     date_val=False):
        """
        Find an existing quality cost record matching the given product, vendor, or manufacturing order
        within the same calendar month. If none exists, create a new one.
        """
        if not date_val:
            date_val = fields.Date.today()
        # Find by month, product, vendor, and/or production
        start_date = date_val.replace(day=1)
        # End date of month
        if date_val.month == 12:
            end_date = date_val.replace(year=date_val.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end_date = date_val.replace(month=date_val.month + 1, day=1) - timedelta(days=1)

        domain = [
            ('date', '>=', start_date),
            ('date', '<=', end_date),
        ]
        if product:
            domain.append(('product_id', '=', product.id))
        else:
            domain.append(('product_id', '=', False))

        if vendor:
            domain.append(('vendor_id', '=', vendor.id))
        else:
            domain.append(('vendor_id', '=', False))

        if production:
            domain.append(('production_id', '=', production.id))
        else:
            domain.append(('production_id', '=', False))

        # CoQ records are system-maintained buckets: Quality Users only read them,
        # so finding / creating the bucket for a cost line runs as superuser.
        coq = self.sudo().search(domain, limit=1)
        if not coq:
            # Create a new quality.cost record
            name = self.env['ir.sequence'].sudo().next_by_code('quality.cost.seq') or 'New'
            coq = self.sudo().create({
                'name': name,
                'product_id': product.id if product else False,
                'vendor_id': vendor.id if vendor else False,
                'production_id': production.id if production else False,
                'date': date_val,
            })
        return coq.with_env(self.env)

    @api.model
    def get_coq_dashboard_filters(self):
        """
        Retrieve available products, vendors, and companies to populate selection filters in the CoQ dashboard.
        """
        products = self.env['product.product'].search_read([('active', '=', True)], ['id', 'display_name'])
        vendors = self.env['res.partner'].search_read([('active', '=', True), ('is_company', '=', True)],
                                                      ['id', 'display_name'])
        companies = [{'id': company.id, 'name': company.name} for company in self.env.user.company_ids]
        return {
            'products': products,
            'vendors': vendors,
            'companies': companies,
        }

    @api.model
    def get_coq_dashboard_data(self, period=False, start_date=False, end_date=False, product_id=False, vendor_id=False,
                               company_id=False, docids=False):
        """
        Aggregate and calculate dashboard statistics (prevention, appraisal, internal/external failures, total CoQ,
        quality score, cost reduction %, and monthly/vendor cost distributions) based on selected filters.
        """
        domain = []
        if docids:
            domain.append(('id', 'in', docids))
        elif period:
            today = fields.Date.today()
            if period == 'Today':
                domain.append(('date', '=', today))
            elif period == 'This week':
                start = today - timedelta(days=today.weekday())
                domain.append(('date', '>=', start))
                domain.append(('date', '<=', today))
            elif period == 'This month':
                start = today.replace(day=1)
                domain.append(('date', '>=', start))
                domain.append(('date', '<=', today))
            elif period == 'This quarter':
                quarter = (today.month - 1) // 3 + 1
                start = date(today.year, 3 * quarter - 2, 1)
                domain.append(('date', '>=', start))
                domain.append(('date', '<=', today))
            elif period == 'This year':
                start = date(today.year, 1, 1)
                domain.append(('date', '>=', start))
                domain.append(('date', '<=', today))
            elif period == 'Custom Date' and start_date and end_date:
                domain.append(('date', '>=', fields.Date.to_date(start_date)))
                domain.append(('date', '<=', fields.Date.to_date(end_date)))

        if product_id:
            domain.append(('product_id', '=', int(product_id)))
        if vendor_id:
            domain.append(('vendor_id', '=', int(vendor_id)))
        if company_id:
            domain.append(('company_id', '=', int(company_id)))

        records = self.search(domain)

        prevention_cost = sum(records.mapped('prevention_cost'))
        appraisal_cost = sum(records.mapped('appraisal_cost'))
        internal_failure_cost = sum(records.mapped('internal_failure_cost'))
        external_failure_cost = sum(records.mapped('external_failure_cost'))
        total_coq = prevention_cost + appraisal_cost + internal_failure_cost + external_failure_cost

        # Quality Score Calculation
        check_domain = [('state', '=', 'completed')]
        if product_id:
            check_domain.append(('product_id', '=', int(product_id)))
        if vendor_id:
            check_domain.append(('picking_id.partner_id', '=', int(vendor_id)))
        if company_id:
            check_domain.append(('company_id', '=', int(company_id)))
        # Apply date filters if active
        if period and period != 'Custom Date':
            today = fields.Date.today()
            if period == 'Today':
                check_domain.append(('date_completed', '>=', today))
            elif period == 'This week':
                start = today - timedelta(days=today.weekday())
                check_domain.append(('date_completed', '>=', start))
            elif period == 'This month':
                start = today.replace(day=1)
                check_domain.append(('date_completed', '>=', start))
            elif period == 'This quarter':
                quarter = (today.month - 1) // 3 + 1
                start = date(today.year, 3 * quarter - 2, 1)
                check_domain.append(('date_completed', '>=', start))
            elif period == 'This year':
                start = date(today.year, 1, 1)
                check_domain.append(('date_completed', '>=', start))
        elif period == 'Custom Date' and start_date and end_date:
            check_domain.append(('date_completed', '>=', fields.Date.to_date(start_date)))
            check_domain.append(('date_completed', '<=', fields.Date.to_date(end_date)))

        checks = self.env['quality.check'].search(check_domain)
        total_checks = len(checks)
        passed_checks = len(checks.filtered(lambda c: c.result == 'pass'))
        quality_score = (passed_checks / total_checks * 100.0) if total_checks > 0 else 100.0

        # Cost Reduction % Calculation
        today = fields.Date.today()
        current_month_start = today.replace(day=1)
        prev_month_end = current_month_start - timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)

        current_coqs = self.search([('date', '>=', current_month_start), ('date', '<=', today)])
        current_total = sum(current_coqs.mapped('total_coq'))

        prev_coqs = self.search([('date', '>=', prev_month_start), ('date', '<=', prev_month_end)])
        prev_total = sum(prev_coqs.mapped('total_coq'))

        cost_reduction = 0.0
        if prev_total > 0:
            cost_reduction = ((prev_total - current_total) / prev_total) * 100.0

        # 1. Monthly Trend (last 6 months)
        labels = []
        prevention_trend = []
        appraisal_trend = []
        internal_trend = []
        external_trend = []
        total_trend = []

        for i in range(5, -1, -1):
            m_date = today - timedelta(days=30 * i)
            m_start = m_date.replace(day=1)
            if m_date.month == 12:
                m_end = m_date.replace(year=m_date.year + 1, month=1, day=1) - timedelta(days=1)
            else:
                m_end = m_date.replace(month=m_date.month + 1, day=1) - timedelta(days=1)

            labels.append(m_start.strftime('%B %Y'))

            month_domain = [('date', '>=', m_start), ('date', '<=', m_end)]
            if product_id:
                month_domain.append(('product_id', '=', int(product_id)))
            if vendor_id:
                month_domain.append(('vendor_id', '=', int(vendor_id)))
            if company_id:
                month_domain.append(('company_id', '=', int(company_id)))

            month_records = self.search(month_domain)

            p_cost = sum(month_records.mapped('prevention_cost'))
            a_cost = sum(month_records.mapped('appraisal_cost'))
            i_cost = sum(month_records.mapped('internal_failure_cost'))
            e_cost = sum(month_records.mapped('external_failure_cost'))
            t_cost = p_cost + a_cost + i_cost + e_cost

            prevention_trend.append(p_cost)
            appraisal_trend.append(a_cost)
            internal_trend.append(i_cost)
            external_trend.append(e_cost)
            total_trend.append(t_cost)

        monthly_coq_trend = {
            'labels': labels,
            'datasets': [
                {'label': self.env._('Prevention'), 'data': prevention_trend, 'borderColor': '#2196F3', 'fill': False},
                {'label': self.env._('Appraisal'), 'data': appraisal_trend, 'borderColor': '#4CAF50', 'fill': False},
                {'label': self.env._('Internal Failure'), 'data': internal_trend, 'borderColor': '#FF9800',
                 'fill': False},
                {'label': self.env._('External Failure'), 'data': external_trend, 'borderColor': '#F44336',
                 'fill': False},
                {'label': self.env._('Total CoQ'), 'data': total_trend, 'borderColor': '#9C27B0', 'fill': False},
            ]
        }

        # 2. Cost Distribution
        total_sum = prevention_cost + appraisal_cost + internal_failure_cost + external_failure_cost
        if total_sum > 0:
            dist_data = [
                round((prevention_cost / total_sum) * 100, 2),
                round((appraisal_cost / total_sum) * 100, 2),
                round((internal_failure_cost / total_sum) * 100, 2),
                round((external_failure_cost / total_sum) * 100, 2),
            ]
        else:
            dist_data = [0, 0, 0, 0]

        cost_distribution = {
            'labels': [self.env._('Prevention'), self.env._('Appraisal'), self.env._('Internal Failure'),
                       self.env._('External Failure')],
            'datasets': [{
                'data': dist_data,
                'backgroundColor': ['#2196F3', '#4CAF50', '#FF9800', '#F44336']
            }]
        }

        # 3. Product Quality Cost (Top 5)
        prod_costs = {}
        for r in records:
            if r.product_id:
                p_name = r.product_id.display_name
                prod_costs[p_name] = prod_costs.get(p_name, 0.0) + r.total_coq

        sorted_prod = sorted(prod_costs.items(), key=lambda x: x[1], reverse=True)[:5]
        product_quality_cost = {
            'labels': [x[0] for x in sorted_prod],
            'datasets': [{
                'label': self.env._('Total Quality Cost'),
                'data': [x[1] for x in sorted_prod],
                'backgroundColor': '#7c4dff'
            }]
        }

        # 4. Vendor Cost Comparison (Top 5)
        vendor_costs = {}
        for r in records:
            if r.vendor_id:
                v_name = r.vendor_id.name
                vendor_costs[v_name] = vendor_costs.get(v_name, 0.0) + r.total_coq

        sorted_vendor = sorted(vendor_costs.items(), key=lambda x: x[1], reverse=True)[:5]
        vendor_cost_comparison = {
            'labels': [x[0] for x in sorted_vendor],
            'datasets': [{
                'label': self.env._('Total Quality Cost'),
                'data': [x[1] for x in sorted_vendor],
                'backgroundColor': '#00bcd4'
            }]
        }

        # 5. Failure Analysis
        fails = self.env['quality.cost.internal.failure'].search([('quality_cost_id', 'in', records.ids)])
        fail_types = {
            'scrap': 0.0,
            'rework': 0.0,
            'production_loss': 0.0,
            'material_waste': 0.0,
            'retesting': 0.0,
            'return_to_vendor': 0.0
        }
        for f in fails:
            fail_types[f.failure_type] = fail_types.get(f.failure_type, 0.0) + f.total_cost

        failure_analysis = {
            'labels': [self.env._('Scrap'), self.env._('Rework'), self.env._('Prod. Loss'),
                       self.env._('Material Waste'), self.env._('Retesting'), self.env._('Vendor Return')],
            'datasets': [{
                'label': self.env._('Failure Cost'),
                'data': [
                    fail_types['scrap'],
                    fail_types['rework'],
                    fail_types['production_loss'],
                    fail_types['material_waste'],
                    fail_types['retesting'],
                    fail_types['return_to_vendor']
                ],
                'backgroundColor': '#ff9800'
            }]
        }

        # Fetch Prevention Costs detail for reporting
        prevention_costs_data = []
        for prev in records.mapped('prevention_ids'):
            prevention_costs_data.append({
                'name': prev.name,
                'product_name': prev.product_id.display_name if prev.product_id else '',
                'date': prev.date.strftime('%Y-%m-%d') if prev.date else '',
                'cost_amount': prev.cost_amount,
            })

        return {
            'total_coq': round(total_coq, 2),
            'prevention_cost': round(prevention_cost, 2),
            'appraisal_cost': round(appraisal_cost, 2),
            'internal_failure_cost': round(internal_failure_cost, 2),
            'external_failure_cost': round(external_failure_cost, 2),
            'quality_score': round(quality_score, 2),
            'cost_reduction': round(cost_reduction, 2),
            'monthly_coq_trend': monthly_coq_trend,
            'cost_distribution': cost_distribution,
            'product_quality_cost': product_quality_cost,
            'vendor_cost_comparison': vendor_cost_comparison,
            'failure_analysis': failure_analysis,
            'prevention_costs': prevention_costs_data,
        }

    @api.model
    def action_send_monthly_quality_report(self):
        """
        Cron job action to calculate last month's cumulative Cost of Quality and send a summary
        email to all users in the Quality Manager group.
        """
        today = fields.Date.today()
        first_day_current_month = today.replace(day=1)
        last_month_end = first_day_current_month - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)

        # Find all CoQ records for last month
        coqs = self.search([
            ('date', '>=', last_month_start),
            ('date', '<=', last_month_end),
        ])

        total_prev = sum(coqs.mapped('prevention_cost'))
        total_appr = sum(coqs.mapped('appraisal_cost'))
        total_int = sum(coqs.mapped('internal_failure_cost'))
        total_ext = sum(coqs.mapped('external_failure_cost'))
        total_coq = total_prev + total_appr + total_int + total_ext

        # Send the report to the Quality Managers (queued through the mail template)
        group_mgr = self.env.ref('advanced_quality_management.group_quality_manager', raise_if_not_found=False)
        template = self.env.ref('advanced_quality_management.mail_template_coq_monthly_report',
                                raise_if_not_found=False)
        emails = [user.email_formatted for user in group_mgr.user_ids if user.email] if group_mgr else []
        if template and emails:
            template.with_context(
                month=last_month_start.strftime('%B %Y'),
                total_coq=total_coq,
                prevention=total_prev,
                appraisal=total_appr,
                internal=total_int,
                external=total_ext,
                groups=len(coqs),
            ).send_mail(False, email_values={'email_to': ','.join(emails)})

    @api.model
    def export_coq_excel(self, period=False, start_date=False, end_date=False, product_id=False, vendor_id=False,
                         company_id=False):
        """
        Generate and return a base64 encoded Excel (.xlsx) file containing a structured
        summary and detail tables of the Cost of Quality under the selected filters.
        """
        import io
        import base64
        try:
            import xlsxwriter
        except ImportError:
            raise UserError(self.env._("xlsxwriter is not installed."))

        data = self.get_coq_dashboard_data(period, start_date, end_date, product_id, vendor_id,
                                           company_id=company_id)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Cost of Quality')

        title_style = workbook.add_format(
            {'bold': True, 'font_size': 16, 'align': 'center', 'valign': 'vcenter', 'fg_color': '#1f2937',
             'font_color': '#ffffff'})
        header_style = workbook.add_format(
            {'bold': True, 'font_size': 11, 'align': 'left', 'fg_color': '#7c4dff', 'font_color': '#ffffff',
             'border': 1})
        bold_style = workbook.add_format({'bold': True, 'font_size': 10, 'border': 1})
        cell_style = workbook.add_format({'font_size': 10, 'border': 1})
        num_style = workbook.add_format({'font_size': 10, 'border': 1, 'num_format': '#,##0.00'})

        sheet.merge_range('A1:F2', 'Cost of Quality Report', title_style)
        # readable column widths (labels were being cut off)
        sheet.set_column('A:A', 26)
        sheet.set_column('B:B', 16)
        sheet.set_column('C:C', 4)
        sheet.set_column('D:D', 34)
        sheet.set_column('E:E', 16)
        sheet.set_row(0, 20)
        sheet.set_row(1, 20)

        sheet.write('A4', 'Date Generated:', bold_style)
        sheet.write('B4', str(fields.Date.today()), cell_style)
        sheet.write('A5', 'Filter Period:', bold_style)
        sheet.write('B5', period or 'All', cell_style)

        sheet.write('A7', 'KPI Metrics', header_style)
        sheet.write('B7', 'Value', header_style)
        sheet.write('A8', 'Total Cost of Quality', cell_style)
        sheet.write('B8', data['total_coq'], num_style)
        sheet.write('A9', 'Prevention Cost', cell_style)
        sheet.write('B9', data['prevention_cost'], num_style)
        sheet.write('A10', 'Appraisal Cost', cell_style)
        sheet.write('B10', data['appraisal_cost'], num_style)
        sheet.write('A11', 'Internal Failure Cost', cell_style)
        sheet.write('B11', data['internal_failure_cost'], num_style)
        sheet.write('A12', 'External Failure Cost', cell_style)
        sheet.write('B12', data['external_failure_cost'], num_style)
        sheet.write('A13', 'Quality Score (%)', cell_style)
        sheet.write('B13', data['quality_score'], num_style)
        sheet.write('A14', 'Cost Reduction (%)', cell_style)
        sheet.write('B14', data['cost_reduction'], num_style)

        sheet.write('D7', 'Top Products CoQ', header_style)
        sheet.write('E7', 'Amount', header_style)
        row = 7
        for label, val in zip(data['product_quality_cost']['labels'],
                              data['product_quality_cost']['datasets'][0]['data']):
            sheet.write(row, 3, label, cell_style)
            sheet.write(row, 4, val, num_style)
            row += 1

        workbook.close()
        output.seek(0)
        file_data = base64.b64encode(output.read()).decode('utf-8')
        output.close()

        return {
            'file': file_data,
            'filename': f'Cost_of_Quality_Report_{fields.Date.today()}.xlsx'
        }


class ReportCoqDashboardTemplate(models.AbstractModel):
    _name = 'report.advanced_quality_management.report_coq_dashboard'
    _description = 'Cost of Quality Dashboard PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        """
        Prepare and return the rendering context data required for the Cost of Quality Dashboard PDF report.
        """
        if not data:
            data = {}
        if not data.get('dashboard_data'):
            dashboard_data = self.env['quality.cost'].get_coq_dashboard_data()
            data.update({
                'period': 'all',
                'dashboard_data': dashboard_data,
                'date': fields.Date.today().strftime('%Y-%m-%d'),
            })
        return {
            'doc_ids': docids,
            'doc_model': 'quality.cost',
            'data': data,
        }


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _get_rendering_context_model(self, report):
        """
        Retrieve and return the custom rendering model for HTML/PDF reports if the standard method
        is unable to resolve it from the report name.
        """
        report_model = super()._get_rendering_context_model(report)
        if report_model is None and report.report_name:
            report_model_name = 'report.%s' % report.report_name.lower()
            report_model = self.env.get(report_model_name)
        return report_model
