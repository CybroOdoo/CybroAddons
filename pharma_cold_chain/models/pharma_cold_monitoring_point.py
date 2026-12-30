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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class PharmaColdMonitoringPoint(models.Model):
    """Monitored cold chain storage unit, cold room, refrigerator or transit point."""
    _name = 'pharma.cold.monitoring.point'
    _description = 'Cold Chain Monitoring Point'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name asc'

    name = fields.Char(
        string='Monitoring Point Name',
        required=True,
        tracking=True,
        help='Name of the cold room, refrigerator, or monitored location.',
    )
    code = fields.Char(
        required=True,
        copy=False,
        index=True,
        help='Unique identifier code (e.g. CMP-001).',
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name='res.company',
        default=lambda self: self.env.company,
        required=True,
    )
    point_type = fields.Selection(
        selection=[
            ('cold_room', 'Cold Room (2°C - 8°C)'),
            ('fridge', 'Laboratory Refrigerator (2°C - 8°C)'),
            ('freezer', 'Deep Freezer (-20°C / Ultra-low)'),
            ('warehouse', 'Controlled Room Temperature (15°C - 25°C)'),
            ('transit', 'Shipment / Transit Container'),
        ],
        string='Facility Type',
        default='cold_room',
        required=True,
        tracking=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Delivery / Transfer',
        readonly=True,
        copy=False,
        index=True,
        help='Stock transfer for which this transit monitoring point was automatically created.',
    )
    transit_status = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('close', 'Close'),
        ],
        default='open',
        copy=False,
        tracking=True,
        help='Lifecycle status of a delivery transit monitoring point: Open while in transit, Close once the delivery is done.',
    )
    location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Monitored Stock Location',
        domain="[('usage', '=', 'internal')]",
        tracking=True,
        help='Internal stock location physically monitored by this point.',
    )
    storage_category_id = fields.Many2one(
        comodel_name='stock.storage.category',
        string='Storage Class',
        compute='_compute_storage_category_id',
        store=True,
        readonly=False,
        help='Storage class defining the baseline temperature limits and allowed tolerance duration.',
    )
    logger_id = fields.Many2one(
        comodel_name='maintenance.equipment',
        domain="['|', ('pharma_is_temp_logger', '=', True), ('pharma_logger_type', '!=', False)]",
        string='Temperature Logger / Sensor',
        tracking=True,
        help='Probe or data logger recording temperatures for this monitoring point.',
    )
    logger_calibration_state = fields.Selection(
        related='logger_id.calibration_state',
        string='Logger Calibration',
        readonly=True,
    )
    reading_mode = fields.Selection(
        selection=[
            ('sensor', 'Automated Sensor / Continuous'),
            ('manual', 'Scheduled Logger Upload'),
        ],
        string='Monitoring Mode',
        default='sensor',
        required=True,
    )
    expected_interval_min = fields.Integer(
        string='Expected Reading Interval (Mins)',
        default=15,
        help='Expected frequency of automated sensor readings. Used to detect offline devices.',
    )
    manual_per_day = fields.Integer(
        string='Required Logger Uploads / Day',
        default=2,
        help='Required number of logger file uploads per 24 hours when using Scheduled Logger Upload mode.',
    )
    responsible_id = fields.Many2one(
        comodel_name='res.users',
        string='Responsible Person',
        default=lambda self: self.env.user,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('ok', 'Normal'),
            ('warning', 'Warning / Alert Level'),
            ('excursion', 'Temperature Excursion'),
            ('offline', 'Missing Readings'),
        ],
        string='Status',
        default='ok',
        tracking=True,
        help='Current operational state of this monitoring point.',
    )
    last_reading_value = fields.Float(
        string='Last Reading (°C)',
        digits=(5, 2),
        readonly=True,
    )
    last_reading_on = fields.Datetime(
        string='Last Reading Time',
        readonly=True,
    )
    out_since = fields.Datetime(
        string='Out of Range Since',
        readonly=True,
        help='Timestamp when temperature first breached the permitted limits.',
    )
    open_excursion_id = fields.Many2one(
        comodel_name='pharma.cold.excursion',
        string='Ongoing Excursion',
        readonly=True,
        help='Active open temperature excursion record undergoing investigation.',
    )
    reading_ids = fields.One2many(
        comodel_name='pharma.temperature.reading',
        inverse_name='point_id',
        string='Readings',
    )
    excursion_ids = fields.One2many(
        comodel_name='pharma.cold.excursion',
        inverse_name='point_id',
        string='Excursions',
    )
    reading_count = fields.Integer(
        compute='_compute_counts',
    )
    excursion_count = fields.Integer(
        string='Excursions Count',
        compute='_compute_counts',
    )

    _code_unique = models.Constraint(
        'unique(code, company_id)',
        'The Monitoring Point Code must be unique per company!',
    )

    @api.depends('location_id', 'location_id.storage_category_id', 'picking_id', 'picking_id.move_ids.product_id.storage_category_id')
    def _compute_storage_category_id(self):
        for rec in self:
            if rec.location_id:
                rec.storage_category_id = rec.location_id.storage_category_id
            elif rec.picking_id:
                cold_move = rec.picking_id.move_ids.filtered(
                    lambda m: m.product_id.product_tmpl_id.pharma_cold_chain
                    or (m.product_id.storage_category_id and m.product_id.storage_category_id.pharma_is_cold_chain)
                )[:1]
                if cold_move and cold_move.product_id.storage_category_id:
                    rec.storage_category_id = cold_move.product_id.storage_category_id

    @api.depends('reading_ids', 'excursion_ids')
    def _compute_counts(self):
        for rec in self:
            rec.reading_count = len(rec.reading_ids)
            rec.excursion_count = len(rec.excursion_ids)

    def write(self, vals):
        if 'point_type' in vals and vals['point_type'] != 'transit':
            for rec in self:
                if rec.picking_id or rec.point_type == 'transit':
                    raise UserError(self.env._(
                        "Facility Type cannot be changed from 'Shipment / Transit Container' on transit monitoring point '%s'.",
                        rec.name,
                    ))
        return super().write(vals)

    def _get_effective_limits(self):
        """Resolves temperature limits from transit product limits, storage category, or default values."""
        self.ensure_one()
        if self.point_type == 'transit' and self.picking_id:
            cold_move = self.picking_id.move_ids.filtered(
                lambda m: m.product_id.product_tmpl_id.pharma_cold_chain
                or (m.product_id.storage_category_id and m.product_id.storage_category_id.pharma_is_cold_chain)
            )[:1]
            if cold_move:
                limits = cold_move.product_id._pharma_temp_limits()
                if limits.get('is_cold_chain'):
                    return limits

        cat = self.storage_category_id
        if cat and (cat.pharma_is_cold_chain or cat.pharma_temp_min or cat.pharma_temp_max):
            tol = cat.pharma_excursion_minutes
            return {
                'temp_min': cat.pharma_temp_min,
                'temp_max': cat.pharma_temp_max,
                'alert_min': cat.pharma_alert_min,
                'alert_max': cat.pharma_alert_max,
                'excursion_minutes': tol if (tol is not False and tol is not None) else 15,
            }
        # Fallbacks based on point_type
        defaults = {
            'cold_room': (2.0, 8.0, 3.0, 7.0, 15),
            'fridge': (2.0, 8.0, 3.0, 7.0, 15),
            'freezer': (-25.0, -15.0, -23.0, -17.0, 15),
            'warehouse': (15.0, 25.0, 16.0, 24.0, 30),
            'transit': (2.0, 8.0, 3.0, 7.0, 15),
        }
        t_min, t_max, a_min, a_max, tol = defaults.get(self.point_type, (2.0, 8.0, 3.0, 7.0, 15))
        return {
            'temp_min': t_min,
            'temp_max': t_max,
            'alert_min': a_min,
            'alert_max': a_max,
            'excursion_minutes': tol,
        }

    def _open_excursion_from_window(self, out_start, read_time, readings, t_min, t_max, tol_mins, picking_id=False):
        """Create an excursion covering all out-of-range readings from out_start through read_time."""
        vals_list = [
            r.value for r in readings
            if r.value is not False and r.value is not None
        ]
        peak_max = max(vals_list)
        peak_min = min(vals_list)
        excursion_vals = {
            'point_id': self.id,
            'scope': 'storage' if self.point_type != 'transit' else 'transit',
            'started_on': out_start,
            'max_temp': peak_max,
            'min_temp': peak_min,
            'limit_min': t_min,
            'limit_max': t_max,
            'minutes_allowed': tol_mins,
            'state': 'open',
        }
        if picking_id:
            excursion_vals['picking_id'] = picking_id.id
            excursion_vals['scope'] = 'transit'
        excursion = self.env['pharma.cold.excursion'].sudo().create(excursion_vals)
        readings.sudo().write({'excursion_id': excursion.id})
        if picking_id:
            picking_id.sudo().pharma_transit_state = 'excursion_hold'
            picking_id.sudo().message_post(body=self.env._(
                "COLD CHAIN EXCURSION DETECTED: Reading %(min)s°C to %(max)s°C exceeded permitted range. "
                "Shipment placed ON HOLD pending QA investigation (Excursion %(exc)s).",
                min=peak_min, max=peak_max, exc=excursion.name
            ))
        excursion.sudo().action_quarantine_affected_stock()
        excursion.sudo().action_open_deviation()
        return excursion

    @staticmethod
    def _is_alert_bound_active(bound, t_min, t_max):
        """Treat 0.0 as an active alert bound only when the permitted range spans 0.0."""
        if bound is False or bound is None:
            return False
        if bound == 0.0:
            return (
                t_min is not False and t_min is not None
                and t_max is not False and t_max is not None
                and t_min < 0.0 < t_max
            )
        if t_min is not False and t_min is not None and bound < t_min:
            return False
        if t_max is not False and t_max is not None and bound > t_max:
            return False
        return True

    def _process_reading(self, reading):
        """Analyzes a new reading, evaluates tolerance duration and declares excursions."""
        self.ensure_one()
        limits = self._get_effective_limits()
        t_min = limits.get('temp_min')
        t_max = limits.get('temp_max')
        a_min = limits.get('alert_min')
        a_max = limits.get('alert_max')
        tol_mins = limits.get('excursion_minutes')
        if tol_mins is False or tol_mins is None:
            tol_mins = 15

        val = reading.value
        read_time = reading.read_on or fields.Datetime.now()

        # Update last known measurement
        self.last_reading_value = val
        self.last_reading_on = read_time

        # Check if out of permitted limits (comparing explicitly against None/False so 0.0 works)
        is_out = False
        if t_min is not False and t_min is not None and val < t_min:
            is_out = True
        elif t_max is not False and t_max is not None and val > t_max:
            is_out = True

        if is_out:
            reading.status = 'out_of_range'
            if not self.out_since:
                self.out_since = read_time

            out_start = self.out_since or read_time
            duration_mins = (read_time - out_start).total_seconds() / 60.0

            if duration_mins >= tol_mins:
                if not self.open_excursion_id:
                    prior_readings = self.env['pharma.temperature.reading'].search([
                        ('point_id', '=', self.id),
                        ('read_on', '>=', out_start),
                        ('read_on', '<=', read_time),
                        ('excursion_id', '=', False),
                    ])
                    all_exc_readings = prior_readings | reading
                    excursion = self._open_excursion_from_window(
                        out_start, read_time, all_exc_readings, t_min, t_max, tol_mins,
                        picking_id=reading.picking_id,
                    )
                    self.open_excursion_id = excursion.id
                    self.state = 'excursion'
                    self.message_post(body=self.env._(
                        "TEMPERATURE EXCURSION DETECTED: Reading %(val)s°C exceeded permitted range [%(min)s°C - %(max)s°C] "
                        "for %(dur).1f minutes (tolerance %(tol)d mins). Excursion %(exc)s opened.",
                        val=val, min=t_min, max=t_max, dur=duration_mins, tol=tol_mins, exc=excursion.name
                    ))
                else:
                    # Update ongoing excursion min / max and re-check newly breached products
                    exc = self.open_excursion_id.sudo()
                    reading.excursion_id = exc.id
                    worsened = False
                    if exc.max_temp is None or exc.max_temp is False or val > exc.max_temp:
                        exc.max_temp = val
                        worsened = True
                    if exc.min_temp is None or exc.min_temp is False or val < exc.min_temp:
                        exc.min_temp = val
                        worsened = True
                    if worsened:
                        exc.action_quarantine_affected_stock()
                        if exc.picking_id and exc.hold_line_ids.filtered(lambda line: line.state == 'held'):
                            exc.picking_id.sudo().pharma_transit_state = 'excursion_hold'
            else:
                if self.state != 'excursion':
                    self.state = 'warning'
        else:
            # Value is inside permitted range
            is_alert = False
            if self._is_alert_bound_active(a_min, t_min, t_max) and val < a_min:
                is_alert = True
            elif self._is_alert_bound_active(a_max, t_min, t_max) and val > a_max:
                is_alert = True

            if is_alert:
                reading.status = 'alert'
                if self.state not in ('excursion', 'warning'):
                    self.state = 'warning'
                    self.message_post(body=self.env._(
                        "Cold chain early warning: Reading %(val)s°C entered alert threshold [%(amin)s°C - %(amax)s°C].",
                        val=val, amin=a_min, amax=a_max
                    ))
            else:
                reading.status = 'in_range'

            # If temperature was previously out of range
            if self.out_since and not self.open_excursion_id:
                duration_mins = (read_time - self.out_since).total_seconds() / 60.0
                if duration_mins >= tol_mins:
                    # Out-of-range spanned >= tolerance between spaced readings before recovering
                    out_readings = self.env['pharma.temperature.reading'].search([
                        ('point_id', '=', self.id),
                        ('read_on', '>=', self.out_since),
                        ('read_on', '<', read_time),
                        ('status', '=', 'out_of_range'),
                        ('excursion_id', '=', False),
                    ])
                    if out_readings:
                        exc = self._open_excursion_from_window(
                            self.out_since, read_time, out_readings, t_min, t_max, tol_mins,
                            picking_id=reading.picking_id or out_readings[-1].picking_id,
                        )
                        exc.ended_on = read_time
                        self.message_post(body=self.env._(
                            "TEMPERATURE EXCURSION DETECTED & RECOVERED: Out-of-range duration %(dur).1f minutes "
                            "exceeded tolerance (%(tol)d mins) before returning to %(val)s°C. Excursion %(exc)s recorded.",
                            dur=duration_mins, tol=tol_mins, val=val, exc=exc.name,
                        ))
                    self.out_since = False
                    self.state = 'warning' if is_alert else 'ok'
                else:
                    self.message_post(body=self.env._(
                        "Temperature returned to normal (%(val)s°C). Transient spike resolved without excursion.",
                        val=val
                    ))
                    self.out_since = False
                    self.state = 'warning' if is_alert else 'ok'
            elif self.open_excursion_id:
                # An ongoing excursion has recovered
                exc = self.open_excursion_id.sudo()
                exc.ended_on = read_time
                self.message_post(body=self.env._(
                    "Temperature recovered to %(val)s°C. Excursion %(exc)s closed at %(time)s.",
                    val=val, exc=exc.name, time=read_time
                ))
                self.open_excursion_id = False
                self.out_since = False
                self.state = 'warning' if is_alert else 'ok'
            else:
                if self.state in ('warning', 'offline') and not is_alert:
                    self.state = 'ok'

    def _schedule_offline_activity(self, summary, note):
        """Schedule a To-Do activity for the responsible user if no identical open activity exists."""
        self.ensure_one()
        if not self.responsible_id:
            return
        todo_type = self.env.ref('mail.mail_activity_data_todo')
        existing = self.activity_ids.filtered(
            lambda a: a.activity_type_id == todo_type and a.summary == summary
        )
        if not existing:
            self.activity_schedule(
                activity_type_id=todo_type.id,
                summary=summary,
                note=note,
                user_id=self.responsible_id.id,
            )

    @api.model
    def _cron_check_offline_points(self):
        """Cron: flags monitoring points that have missed sensor readings."""
        now = fields.Datetime.now()
        points = self.search([
            ('active', '=', True),
            ('reading_mode', '=', 'sensor'),
            '|', ('point_type', '!=', 'transit'), ('transit_status', '!=', 'close'),
        ])
        for pt in points:
            interval = pt.expected_interval_min or 15
            threshold = now - timedelta(minutes=interval * 2)
            last = pt.last_reading_on or pt.create_date
            if last and last < threshold and pt.state != 'excursion':
                pt.state = 'offline'
                pt._schedule_offline_activity(
                    summary=self.env._("Monitoring Point %s is Offline", pt.name),
                    note=self.env._("No temperature reading received since %s. Please check sensor hardware.", last),
                )

        # Check scheduled logger file uploads for points in 'manual' mode
        self._cron_check_scheduled_logger_uploads()

    @api.model
    def _cron_check_scheduled_logger_uploads(self):
        """Cron: flags monitoring points in Scheduled Logger Upload mode that missed required daily uploads."""
        now = fields.Datetime.now()
        window_start = now - timedelta(hours=24)
        Reading = self.env['pharma.temperature.reading']
        points = self.search([
            ('active', '=', True),
            ('reading_mode', '=', 'manual'),
            ('manual_per_day', '>', 0),
            '|', ('point_type', '!=', 'transit'), ('transit_status', '!=', 'close'),
        ])
        for pt in points:
            # Skip brand-new points within their first 24 hours
            if pt.create_date and pt.create_date > window_start:
                continue
            readings = Reading.search([
                ('point_id', '=', pt.id),
                ('origin', '=', 'file'),
                ('create_date', '>=', window_start),
            ])
            distinct_uploads = len({r.file_checksum or r.import_ref or r.id for r in readings})
            if distinct_uploads < pt.manual_per_day and pt.state != 'excursion':
                pt.state = 'offline'
                pt._schedule_offline_activity(
                    summary=self.env._("Missing Logger Upload for %s", pt.name),
                    note=self.env._(
                        "Expected %(req)d logger file upload(s) in the last 24 hours, "
                        "but only %(got)d found. Please upload the logger file.",
                        req=pt.manual_per_day, got=distinct_uploads,
                    ),
                )

    def action_view_readings(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_cold_chain.pharma_temperature_reading_action')
        action['domain'] = [('point_id', '=', self.id)]
        ctx = {'default_point_id': self.id}
        if self.point_type == 'transit' and self.transit_status == 'close':
            ctx.update({'create': False, 'edit': False, 'delete': False})
        action['context'] = ctx
        return action

    def action_view_excursions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_cold_chain.pharma_cold_excursion_action')
        action['domain'] = [('point_id', '=', self.id)]
        action['context'] = {'default_point_id': self.id}
        return action

