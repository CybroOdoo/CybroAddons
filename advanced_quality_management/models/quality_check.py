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
from datetime import datetime, date, timedelta


class QualityCheck(models.Model):
    _name = 'quality.check'
    _description = 'Quality Control Check'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New',
                       help='Unique reference sequence for the quality check.')
    point_id = fields.Many2one('quality.point', string='Quality Point', ondelete='restrict',
                               help='The quality checkpoint configuration determining the rules for this check.')
    product_id = fields.Many2one('product.product', required=True, help='Product being inspected.')
    picking_id = fields.Many2one('stock.picking', string='Transfer', ondelete='cascade',
                                 help='Associated stock picking.')
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order', ondelete='cascade',
                                    help='Associated manufacturing order.')

    picking_product_ids = fields.Many2many('product.product', compute='_compute_picking_product_ids',
                                           help='Helper field to restrict products in the UI based on the transfer.')
    production_product_id = fields.Many2one('product.product', related='production_id.product_id',
                                            string='Manufacturing Order Product', readonly=True,
                                            help='The finished product of the associated Manufacturing Order.')
    point_team_id = fields.Many2one('quality.team', related='point_id.team_id', string='Point Quality Team',
                                    readonly=True, help='The default quality team defined on the quality point.')
    product_categ_id = fields.Many2one('product.category', related='product_id.categ_id', string='Product Category',
                                       readonly=True, help='Category of the inspected product.')

    team_id = fields.Many2one('quality.team', string='Quality Team', required=True,
                              help='The quality control team executing this inspection.')
    user_id = fields.Many2one('res.users', string='Inspector', tracking=True,
                              help='The user/inspector assigned to perform this quality check.')

    validation_type = fields.Selection(
        related='point_id.validation_type', readonly=True,
        help='Validation type (Pass/Fail, Measurement, Notes) inherited from the quality point.'
    )
    instructions = fields.Html(related='point_id.instructions', readonly=True,
                               help='Detailed inspection instructions inherited from the quality point.')

    measure = fields.Float(string='Actual Measure', tracking=True,
                           help='The actual measured value recorded by the inspector.')
    norm = fields.Float(related='point_id.norm', readonly=True,
                        help='The target measure value expected for this check.')
    tolerance_min = fields.Float(related='point_id.tolerance_min', readonly=True,
                                 help='Minimum acceptable measured value.')
    tolerance_max = fields.Float(related='point_id.tolerance_max', readonly=True,
                                 help='Maximum acceptable measured value.')
    norm_unit = fields.Char(related='point_id.norm_unit', readonly=True,
                            help='Unit of measure (e.g. mm, V, kg) for the target standard.')

    notes = fields.Text(string='Inspection Notes', tracking=True,
                        help='Descriptive notes or comments recorded during the inspection.')
    attachment_ids = fields.Many2many('ir.attachment', string='Evidence Attachments',
                                      help='Documents or pictures attached as physical evidence of the inspection.')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('assigned', 'Assigned'),
        ('in_progress', 'In Progress'),
        ('passed', 'Passed'),
        ('failed', 'Failed'),
        ('completed', 'Completed')
    ], default='draft', required=True, tracking=True,
        help='The lifecycle state of this quality check.')

    result = fields.Selection([
        ('pass', 'Pass'),
        ('fail', 'Fail')
    ], string='Inspection Result', readonly=True,
        help='The final outcome of the quality check: Pass or Fail.')

    alert_id = fields.Many2one('quality.alert', string='Quality Alert', readonly=True,
                               help='The quality alert raised due to this check failing.')
    date_completed = fields.Datetime(string='Completion Date', readonly=True,
                                     help='Timestamp when this quality check was marked completed.')
    qty_to_check = fields.Float(string='Quantity to Check', compute='_compute_qty_to_check', store=True,
                                help='Total quantity of products to be checked under this quality inspection.')
    qty_passed = fields.Float(string='Passed Quantity', default=0.0, tracking=True,
                              help='Quantity of products that successfully passed the quality checks.')
    qty_failed = fields.Float(string='Failed Quantity', default=0.0, tracking=True,
                              help='Quantity of products that failed the quality checks.')

    predictive_pass_rate = fields.Float(string='Predictive Pass Rate (%)', compute='_compute_predictions', store=True,
                                        help='Statistically predicted probability of the product passing the check.')
    predictive_fail_rate = fields.Float(string='Predictive Fail Rate (%)', compute='_compute_predictions', store=True,
                                        help='Statistically predicted probability of the product failing the check.')
    prediction_basis = fields.Char(compute='_compute_predictions', store=True,
                                   help='The historical data or criteria used to calculate the quality predictions.')
    prediction_level = fields.Selection([
        ('high_pass', 'High Pass Probability'),
        ('medium_pass', 'Medium Pass Probability'),
        ('neutral', 'Even Odds / New Record'),
        ('medium_fail', 'Medium Failure Risk'),
        ('high_fail', 'High Failure Risk')
    ], compute='_compute_predictions', store=True,
        help='The categorized risk level computed for this quality check.')
    prediction_summary_html = fields.Html(
        string='Prediction Summary', compute='_compute_prediction_summary_html',
        help='A formatted HTML description summarizing the statistical quality performance predictions.'
    )

    @api.depends('picking_id.move_ids', 'production_id.product_qty', 'product_id')
    def _compute_qty_to_check(self):
        """
        Compute the total quantity of the product to be checked under this quality check,
        defaulting from stock moves (for transfers) or planned quantity (for manufacturing orders).
        """
        for check in self:
            if check.picking_id:
                moves = check.picking_id.move_ids.filtered(lambda m: m.product_id == check.product_id)
                check.qty_to_check = sum(moves.mapped('product_uom_qty'))
            elif check.production_id:
                check.qty_to_check = check.production_id.product_qty
            else:
                check.qty_to_check = 1.0

    @api.depends('picking_id')
    def _compute_picking_product_ids(self):
        """
        Compute the list of products associated with the picking to help with domain filtering.
        """
        for check in self:
            if check.picking_id:
                check.picking_product_ids = check.picking_id.move_ids.mapped('product_id')
            else:
                check.picking_product_ids = self.env['product.product']

    @api.onchange('point_id')
    def _onchange_point_id(self):
        """
        Automatically populate the quality team and responsible user when a control point is selected.
        """
        if self.point_id:
            self.team_id = self.point_id.team_id
            self.user_id = self.point_id.user_id

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create a new quality check record. Overridden to generate a unique sequence name if none exists.
        """
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('quality.check.seq') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        """
        Write updates to the quality check. Complete quality checks are read-only and raise UserError if modified.
        """
        for check in self:
            if check.state == 'completed' and not self.env.context.get('bypass_qc_readonly'):
                allowed = {'alert_id', 'active'}
                if not set(vals.keys()).issubset(allowed):
                    raise UserError(self.env._("Completed quality checks cannot be edited."))
        return super().write(vals)

    def action_assign(self):
        """
        Assign the quality check to a user and change the state to 'assigned'.
        """
        for check in self:
            vals = {'state': 'assigned'}
            if not check.user_id:
                vals['user_id'] = self.env.user.id
            check.write(vals)

    def action_start(self):
        """
        Start the quality check by moving its state to 'in_progress'.
        """
        self.write({'state': 'in_progress'})

    def action_pass(self):
        """
        Mark the quality check as passed, updating quantities, state, and result.
        """
        for check in self:
            if check.validation_type == 'measurement':
                # Warn if outside range, but allow manual action if preferred, or auto-fail
                if check.tolerance_min or check.tolerance_max:
                    if check.measure < check.tolerance_min or check.measure > check.tolerance_max:
                        raise UserError(self.env._("Measurement is outside tolerance limits. Mark as Failed instead."))
            check.write({
                'qty_passed': check.qty_to_check,
                'qty_failed': 0.0,
                'state': 'passed',
                'result': 'pass'
            })

    def action_fail(self):
        """
        Mark the quality check as failed. Overridden to auto-create quality alerts,
        generate internal failure costs for non-pickings immediately, and notify
        the vendor via email if it's a purchase.
        """
        for check in self:
            vals = {
                'state': 'failed',
                'result': 'fail'
            }
            if not check.qty_failed and not check.qty_passed:
                vals.update({
                    'qty_failed': check.qty_to_check,
                    'qty_passed': 0.0
                })
            check.write(vals)
            check._create_alert()
            if not check.picking_id:
                check._create_internal_failure_cost()

            # Notify the vendor of the receipt (queued through the mail template)
            if check.picking_id.partner_id.email:
                template = self.env.ref('advanced_quality_management.mail_template_check_failed_vendor',
                                        raise_if_not_found=False)
                if template:
                    template.send_mail(check.id)

    def action_complete(self):
        """
        Complete the quality check, validating input parameters and creating appraisal costs.
        """
        for check in self:
            if check.state not in ('passed', 'failed'):
                raise UserError(self.env._("Please mark the check as Passed or Failed first."))
            if check.validation_type == 'measurement' and not check.measure:
                raise UserError(self.env._("Actual Measure field is mandatory for measurement checks."))
            if check.validation_type == 'notes' and not check.notes:
                raise UserError(self.env._("Inspection Notes field is mandatory for notes checks."))

            if check.qty_to_check > 0.0:
                if abs((check.qty_passed + check.qty_failed) - check.qty_to_check) > 0.0001:
                    raise UserError(self.env._("The sum of Passed Quantity (%(passed)s) and Failed Quantity "
                                               "(%(failed)s) must equal the total Quantity to Check (%(total)s).",
                                               passed=check.qty_passed,
                                               failed=check.qty_failed,
                                               total=check.qty_to_check))

            check.write({
                'state': 'completed',
                'date_completed': fields.Datetime.now()
            })
            check._create_appraisal_cost()

    def _create_appraisal_cost(self):
        """
        Create an appraisal cost record for this quality check using parameters
        from the control point or product template.
        """
        self.ensure_one()
        existing = self.env['quality.cost.appraisal'].search([('check_id', '=', self.id)], limit=1)
        if not existing:
            point = self.point_id
            product = self.product_id

            inspection_cost = point.inspection_cost if point else 0.0
            if not inspection_cost and product:
                inspection_cost = product.inspection_cost

            labor_cost = point.labor_cost if point else 0.0
            if not labor_cost and product:
                labor_cost = product.labor_cost

            test_cost = point.test_cost if point else 0.0
            if not test_cost and product:
                test_cost = product.test_cost

            vendor = False
            if self.picking_id:
                vendor = self.picking_id.partner_id
            elif self.production_id:
                vendor = False
            elif product.seller_ids:
                vendor = product.seller_ids[0].partner_id

            self.env['quality.cost.appraisal'].create({
                'check_id': self.id,
                'inspection_cost': inspection_cost,
                'labor_cost': labor_cost,
                'test_cost': test_cost,
                'vendor_id': vendor.id if vendor else False,
                'date': fields.Date.today(),
            })

    def _create_internal_failure_cost(self):
        """
        Create an internal failure cost record for this quality check. Retesting
        failures calculate rework and delay costs, and manufacturing orders map
        to the responsible user's partner instead of a vendor. Customer returns are skipped.
        """
        self.ensure_one()
        is_cust_ret = (
            self.picking_id and
            self.picking_id.picking_type_id.code == 'incoming' and
            self.picking_id.location_id.usage == 'customer'
        )
        if is_cust_ret:
            return
        existing = self.env['quality.cost.internal.failure'].sudo().search([('check_id', '=', self.id)], limit=1)
        if not existing:
            failure_type = 'retesting'
            if self.production_id:
                failure_type = 'rework'

            vendor = False
            if self.production_id:
                vendor = self.production_id.user_id.partner_id if self.production_id.user_id else False
            elif self.picking_id:
                vendor = self.picking_id.partner_id
            elif self.product_id.seller_ids:
                vendor = self.product_id.seller_ids[0].partner_id

            qty = self.qty_failed if self.qty_failed > 0.0 else 0.0
            if not qty:
                if self.picking_id:
                    moves = self.picking_id.move_ids.filtered(lambda m: m.product_id == self.product_id)
                    qty = sum(moves.mapped('product_uom_qty')) or 1.0
                elif self.production_id:
                    qty = self.production_id.product_qty or 1.0
                else:
                    qty = 1.0

            material_loss = qty * self.product_id.standard_price

            rework_cost = 0.0
            delay_cost = 0.0
            if failure_type == 'retesting':
                point = self.point_id
                product = self.product_id
                inspection = point.inspection_cost if point else 0.0
                if not inspection and product:
                    inspection = product.inspection_cost
                labor = point.labor_cost if point else 0.0
                if not labor and product:
                    labor = product.labor_cost
                test = point.test_cost if point else 0.0
                if not test and product:
                    test = product.test_cost
                rework_cost = inspection + labor + test

                # Delay cost added accordingly (difference in scheduled date if in past)
                scheduled_date = False
                if self.picking_id and self.picking_id.scheduled_date:
                    scheduled_date = self.picking_id.scheduled_date
                elif self.production_id and self.production_id.date_start:
                    scheduled_date = self.production_id.date_start

                if scheduled_date:
                    scheduled_date_val = fields.Datetime.to_datetime(scheduled_date).date()
                    today_val = fields.Date.today()
                    if today_val > scheduled_date_val:
                        days_delayed = (today_val - scheduled_date_val).days
                        delay_cost = days_delayed * 50.0

            self.env['quality.cost.internal.failure'].create({
                'check_id': self.id,
                'failure_type': failure_type,
                'product_id': self.product_id.id,
                'failed_qty': qty,
                'material_loss': material_loss,
                'rework_cost': rework_cost,
                'delay_cost': delay_cost,
                'vendor_id': vendor.id if vendor else False,
                'production_id': self.production_id.id if self.production_id else False,
                'picking_id': self.picking_id.id if self.picking_id else False,
                'date': fields.Date.today(),
            })

    def _create_alert(self):
        """
        Create a quality alert record associated with this failed quality check.
        """
        self.ensure_one()
        if not self.alert_id:
            alert = self.env['quality.alert'].create({
                'check_id': self.id,
                'product_id': self.product_id.id,
                'quantity': self.qty_failed or 1.0,
                'team_id': self.team_id.id,
                'user_id': self.user_id.id or self.env.user.id,
                'state': 'new',
                'priority': '2',
                'root_cause': 'other',
            })
            self.write({'alert_id': alert.id})

    @api.model
    def get_dashboard_data(self, value, start_date=None, end_date=None):
        """
        Calculate and return quality-related metrics (checks, alerts, success rates, trends)
        for the dashboard page under different time filters.
        """
        today = date.today()
        domain_checks = []
        domain_alerts = []

        if value == 'Today':
            start = datetime.combine(today, datetime.min.time())
            end = datetime.combine(today, datetime.max.time())
            domain_checks += [('create_date', '>=', start), ('create_date', '<=', end)]
            domain_alerts += [('create_date', '>=', start), ('create_date', '<=', end)]
        elif value == 'This week':
            start = today - timedelta(days=today.weekday())
            end = start + timedelta(days=6)
            start_dt = datetime.combine(start, datetime.min.time())
            end_dt = datetime.combine(end, datetime.max.time())
            domain_checks += [('create_date', '>=', start_dt), ('create_date', '<=', end_dt)]
            domain_alerts += [('create_date', '>=', start_dt), ('create_date', '<=', end_dt)]
        elif value == 'This month':
            start = today.replace(day=1)
            if today.month == 12:
                end = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
            else:
                end = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
            start_dt = datetime.combine(start, datetime.min.time())
            end_dt = datetime.combine(end, datetime.max.time())
            domain_checks += [('create_date', '>=', start_dt), ('create_date', '<=', end_dt)]
            domain_alerts += [('create_date', '>=', start_dt), ('create_date', '<=', end_dt)]
        elif value == 'Custom Date' and start_date and end_date:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.combine(datetime.strptime(end_date, '%Y-%m-%d').date(), datetime.max.time())
            domain_checks += [('create_date', '>=', start_dt), ('create_date', '<=', end_dt)]
            domain_alerts += [('create_date', '>=', start_dt), ('create_date', '<=', end_dt)]

        # Aggregate in SQL instead of loading every check in memory
        result_counts = dict(self._read_group(domain_checks, ['result'], ['__count']))
        passed_checks = result_counts.get('pass', 0)
        failed_checks = result_counts.get('fail', 0)
        total_checks = sum(result_counts.values())
        pass_rate = round((passed_checks / total_checks * 100), 2) if total_checks > 0 else 0
        open_alerts = self.env['quality.alert'].search_count(domain_alerts + [('state', '!=', 'closed')])

        # 1. Pass vs Fail Analysis
        pass_fail_chart = {
            'labels': [self.env._('Passed'), self.env._('Failed')],
            'datasets': [{
                'data': [passed_checks, failed_checks],
                'backgroundColor': ['#00bfa5', '#ff5252']
            }]
        }

        # 2. Monthly Inspection Trend (Last 6 Months chronologically)
        trend_months = []
        for i in range(5, -1, -1):
            m_date = today - timedelta(days=i * 30)
            trend_months.append(m_date.strftime('%B %Y'))

        trend_data = {m: 0 for m in trend_months}
        for month, count in self._read_group(domain_checks, ['create_date:month'], ['__count']):
            m_str = month.strftime('%B %Y')
            if m_str in trend_data:
                trend_data[m_str] += count

        monthly_trend = {
            'labels': list(trend_data.keys()),
            'datasets': [{
                'label': self.env._('Inspections'),
                'data': list(trend_data.values()),
                'backgroundColor': '#7c4dff',
                'borderColor': '#7c4dff',
                'fill': False,
            }]
        }

        # 3. Team Performance Analysis
        team_counts = {
            (team.id, result): count
            for team, result, count in self._read_group(
                domain_checks + [('result', 'in', ('pass', 'fail'))], ['team_id', 'result'], ['__count'])
        }
        teams = self.env['quality.team'].search([('active', '=', True)])
        team_performance = {
            'labels': teams.mapped('name'),
            'datasets': [
                {
                    'label': self.env._('Passed'),
                    'data': [team_counts.get((team.id, 'pass'), 0) for team in teams],
                    'backgroundColor': '#00bfa5'
                },
                {
                    'label': self.env._('Failed'),
                    'data': [team_counts.get((team.id, 'fail'), 0) for team in teams],
                    'backgroundColor': '#ff5252'
                }
            ]
        }

        # 4. Product Defect Analysis (Top 5 defective products)
        product_defects_map = {}
        for product, count in self._read_group(
                domain_checks + [('result', '=', 'fail')], ['product_id'], ['__count']):
            product_defects_map[product.name] = product_defects_map.get(product.name, 0) + count

        sorted_products = sorted(product_defects_map.items(), key=lambda x: x[1], reverse=True)[:5]
        product_defects = {
            'labels': [x[0] for x in sorted_products],
            'datasets': [{
                'label': self.env._('Defects Count'),
                'data': [x[1] for x in sorted_products],
                'backgroundColor': '#ff9100'
            }]
        }

        return {
            'total_checks': total_checks,
            'passed_checks': passed_checks,
            'failed_checks': failed_checks,
            'pass_rate': pass_rate,
            'open_alerts': open_alerts,
            'pass_fail_chart': pass_fail_chart,
            'monthly_trend': monthly_trend,
            'team_performance': team_performance,
            'product_defects': product_defects
        }

    @api.depends('product_id', 'picking_id', 'picking_id.partner_id', 'production_id')
    def _compute_predictions(self):
        """
        Computes the predictive pass and fail rate percentages based on historical
        records (by product, vendor/partner, manufacturing order, and category).
        Uses a Laplace smoothing estimator to predict quality outcomes.
        """
        for check in self:
            passed_count = 0
            failed_count = 0
            total_checks = 0
            basis = ""
            pass_rate = None
            fail_rate = None

            product = check.product_id

            if not product:
                check.predictive_pass_rate = 50.0
                check.predictive_fail_rate = 50.0
                check.prediction_basis = self.env._("No product selected.")
                check.prediction_level = 'neutral'
                check.prediction_summary_html = ""
                continue

            # Case 1: Purchase Order case (picking_id exists)
            if check.picking_id:
                partner = check.picking_id.partner_id
                if partner:
                    # 1.1 Match Product + Vendor
                    passed_count = self.env['quality.check'].search_count([
                        ('product_id', '=', product.id),
                        ('picking_id.partner_id', '=', partner.id),
                        ('result', '=', 'pass'),
                        ('id', '!=', check._origin.id)
                    ])
                    failed_count = self.env['quality.check'].search_count([
                        ('product_id', '=', product.id),
                        ('picking_id.partner_id', '=', partner.id),
                        ('result', '=', 'fail'),
                        ('id', '!=', check._origin.id)
                    ])
                    total_checks = passed_count + failed_count
                    if total_checks > 0:
                        basis = self.env._("Based on %(checks)s past quality checks for product '%(product)s' from "
                                           "vendor '%(partner)s'.",
                                           checks=total_checks,
                                           product=product.name,
                                           partner=partner.name)
                    else:
                        # 1.2 Combined baseline (Vendor + Product)
                        # Calculate Vendor-wide performance (across all other products)
                        v_passed = self.env['quality.check'].search_count([
                            ('picking_id.partner_id', '=', partner.id),
                            ('result', '=', 'pass'),
                            ('id', '!=', check._origin.id)
                        ])
                        v_failed = self.env['quality.check'].search_count([
                            ('picking_id.partner_id', '=', partner.id),
                            ('result', '=', 'fail'),
                            ('id', '!=', check._origin.id)
                        ])
                        v_total = v_passed + v_failed

                        # Calculate Product-wide performance (across all other vendors)
                        p_passed = self.env['quality.check'].search_count([
                            ('product_id', '=', product.id),
                            ('result', '=', 'pass'),
                            ('id', '!=', check._origin.id)
                        ])
                        p_failed = self.env['quality.check'].search_count([
                            ('product_id', '=', product.id),
                            ('result', '=', 'fail'),
                            ('id', '!=', check._origin.id)
                        ])
                        p_total = p_passed + p_failed

                        alpha = 1
                        v_rate = ((v_passed + alpha) / (v_total + (alpha * 2))) * 100.0 if v_total > 0 else 50.0
                        p_rate = ((p_passed + alpha) / (p_total + (alpha * 2))) * 100.0 if p_total > 0 else 50.0

                        if v_total > 0 or p_total > 0:
                            pass_rate = (v_rate + p_rate) / 2.0
                            fail_rate = 100.0 - pass_rate
                            basis = self.env._("No direct vendor-product history. Prediction based on combined vendor "
                                               "baseline (%(vendor_rate)s%% pass rate) and product baseline "
                                               "(%(product_rate)s%% pass rate).",
                                               vendor_rate=round(v_rate, 1),
                                               product_rate=round(p_rate, 1))
                            total_checks = v_total + p_total
                        else:
                            pass_rate = 50.0
                            fail_rate = 50.0
                            basis = self.env._("First inspection of product '%(product)s' from vendor '%(partner)s'. "
                                               "No historical data available.",
                                               product=product.name,
                                               partner=partner.name)
                            total_checks = 0
                else:
                    # No partner/vendor in picking (internal transfer or similar)
                    passed_count = self.env['quality.check'].search_count([
                        ('product_id', '=', product.id),
                        ('result', '=', 'pass'),
                        ('id', '!=', check._origin.id)
                    ])
                    failed_count = self.env['quality.check'].search_count([
                        ('product_id', '=', product.id),
                        ('result', '=', 'fail'),
                        ('id', '!=', check._origin.id)
                    ])
                    total_checks = passed_count + failed_count
                    if total_checks > 0:
                        basis = self.env._("Based on %(checks)s overall checks for product '%(product)s'.",
                                           checks=total_checks,
                                           product=product.name)
                    else:
                        basis = self.env._("First inspection of product '%s'. No historical data "
                                           "available.", product.name)

            # Case 2: Manufacturing Order case (production_id exists)
            elif check.production_id:
                passed_count = self.env['quality.check'].search_count([
                    ('product_id', '=', product.id),
                    ('production_id', '!=', False),
                    ('result', '=', 'pass'),
                    ('id', '!=', check._origin.id)
                ])
                failed_count = self.env['quality.check'].search_count([
                    ('product_id', '=', product.id),
                    ('production_id', '!=', False),
                    ('result', '=', 'fail'),
                    ('id', '!=', check._origin.id)
                ])
                total_checks = passed_count + failed_count
                if total_checks > 0:
                    basis = self.env._("Based on %(checks)s past manufacturing quality checks for product "
                                       "'%(product)s'.",
                                       checks=total_checks,
                                       product=product.name)
                else:
                    # Fallback to category manufacturing checks
                    categ = product.categ_id
                    if categ:
                        passed_count = self.env['quality.check'].search_count([
                            ('product_id.categ_id', '=', categ.id),
                            ('production_id', '!=', False),
                            ('result', '=', 'pass'),
                            ('id', '!=', check._origin.id)
                        ])
                        failed_count = self.env['quality.check'].search_count([
                            ('product_id.categ_id', '=', categ.id),
                            ('production_id', '!=', False),
                            ('result', '=', 'fail'),
                            ('id', '!=', check._origin.id)
                        ])
                        total_checks = passed_count + failed_count
                        if total_checks > 0:
                            basis = self.env._("No history for this product. Based on %(checks)s manufacturing "
                                               "checks for category '%(categ)s'.",
                                               checks=total_checks,
                                               categ=categ.name)
                        else:
                            basis = self.env._("First manufacturing run of product '%s'. No historical production "
                                               "data available.", product.name)
                    else:
                        basis = self.env._("First manufacturing run of product '%s'. No historical production data "
                                           "available.", product.name)

            # Case 3: Other cases (manual check, etc.)
            else:
                passed_count = self.env['quality.check'].search_count([
                    ('product_id', '=', product.id),
                    ('result', '=', 'pass'),
                    ('id', '!=', check._origin.id)
                ])
                failed_count = self.env['quality.check'].search_count([
                    ('product_id', '=', product.id),
                    ('result', '=', 'fail'),
                    ('id', '!=', check._origin.id)
                ])
                total_checks = passed_count + failed_count
                if total_checks > 0:
                    basis = self.env._("Based on %(checks)s historical checks for product '%(product)s'.",
                                       checks=total_checks,
                                       product=product.name)
                else:
                    basis = self.env._("No historical quality check data available for product '%s'.", product.name)

            if pass_rate is None or fail_rate is None:
                alpha = 1
                pass_rate = ((passed_count + alpha) / (total_checks + (alpha * 2))) * 100.0
                fail_rate = ((failed_count + alpha) / (total_checks + (alpha * 2))) * 100.0

            check.predictive_pass_rate = round(pass_rate, 2)
            check.predictive_fail_rate = round(fail_rate, 2)
            check.prediction_basis = basis

            # Categorize prediction level
            if total_checks == 0:
                level = 'neutral'
            elif pass_rate >= 75.0:
                level = 'high_pass'
            elif pass_rate >= 55.0:
                level = 'medium_pass'
            elif fail_rate >= 75.0:
                level = 'high_fail'
            elif fail_rate >= 55.0:
                level = 'medium_fail'
            else:
                level = 'neutral'

            check.prediction_level = level

    @api.depends('prediction_level', 'predictive_pass_rate', 'predictive_fail_rate', 'prediction_basis')
    def _compute_prediction_summary_html(self):
        """
        Render the prediction summary card (progress bar, risk badge and analysis
        basis) shown on the quality check form, from a QWeb template.
        """
        for check in self:
            check.prediction_summary_html = self.env['ir.qweb']._render(
                'advanced_quality_management.prediction_summary_card', {
                    'level': check.prediction_level or 'neutral',
                    'pass_pct': round(check.predictive_pass_rate or 50.0, 1),
                    'fail_pct': round(check.predictive_fail_rate or 50.0, 1),
                    'basis': check.prediction_basis or self.env._("No historical data available."),
                })
