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
import math
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from .cold_chain_tools import (
    exclude_temp_hold,
    is_exclude_temp_hold,
    is_qa_disposition,
    is_skip_transit_warning,
)


class StockPicking(models.Model):
    """Adapts storage class checking and manages cold chain transit temperature surveillance."""
    _inherit = 'stock.picking'

    pharma_is_cold_chain = fields.Boolean(
        string='Cold Chain Required',
        compute='_compute_pharma_is_cold_chain',
        store=True,
        help='True when this shipment contains products requiring temperature-controlled transport.',
    )
    pharma_temp_logger_id = fields.Many2one(
        comodel_name='maintenance.equipment',
        domain="['|', ('pharma_is_temp_logger', '=', True), ('pharma_logger_type', '!=', False)]",
        string='Transit Temperature Logger',
        tracking=True,
        copy=False,
        help='Data logger or sensor pack accompanying this shipment.',
    )
    pharma_logger_start_time = fields.Datetime(
        string='Logger Started At',
        tracking=True,
        copy=False,
        help='Timestamp when logger was activated at dispatch.',
    )
    pharma_logger_stop_time = fields.Datetime(
        string='Logger Stopped At',
        tracking=True,
        copy=False,
        help='Timestamp when logger was retrieved at customer receipt.',
    )
    pharma_transit_state = fields.Selection(
        selection=[
            ('not_required', 'Not Required'),
            ('pending_logger', 'Pending Logger Assignment'),
            ('logger_started', 'Logger Active / In Transit'),
            ('delivered_verified', 'Delivered & Verified'),
            ('excursion_hold', 'Excursion - On Hold'),
        ],
        string='Cold Chain Transit Status',
        default='not_required',
        compute='_compute_pharma_transit_state',
        store=True,
        readonly=False,
        tracking=True,
    )
    pharma_reading_ids = fields.One2many(
        comodel_name='pharma.temperature.reading',
        inverse_name='picking_id',
        string='Transit Temperature Readings',
    )
    pharma_excursion_ids = fields.One2many(
        comodel_name='pharma.cold.excursion',
        inverse_name='picking_id',
        string='Transit Excursions',
    )
    pharma_reading_count = fields.Integer(
        string='Transit Readings Count',
        compute='_compute_cold_chain_counts',
    )
    pharma_excursion_count = fields.Integer(
        string='Transit Excursion Count',
        compute='_compute_cold_chain_counts',
    )
    pharma_transit_min_temp = fields.Float(
        string='Lowest Transit Temp (°C)',
        compute='_compute_transit_thermal_summary',
        digits=(5, 2),
    )
    pharma_transit_max_temp = fields.Float(
        string='Highest Transit Temp (°C)',
        compute='_compute_transit_thermal_summary',
        digits=(5, 2),
    )
    pharma_transit_mkt = fields.Float(
        string='Transit MKT (°C)',
        compute='_compute_transit_thermal_summary',
        digits=(5, 2),
        help='Mean Kinetic Temperature computed from in-transit measurements.',
    )

    @api.depends('picking_type_code', 'move_ids.product_id', 'move_ids.product_id.product_tmpl_id.pharma_cold_chain')
    def _compute_pharma_is_cold_chain(self):
        for picking in self:
            if picking.picking_type_code != 'outgoing':
                picking.pharma_is_cold_chain = False
                continue
            is_cold = any(
                m.product_id.product_tmpl_id.pharma_cold_chain or
                bool(m.product_id.storage_category_id and m.product_id.storage_category_id.pharma_is_cold_chain)
                for m in picking.move_ids
            )
            picking.pharma_is_cold_chain = is_cold

    @api.depends(
        'pharma_is_cold_chain', 'pharma_temp_logger_id', 'pharma_logger_start_time',
        'pharma_reading_ids', 'pharma_excursion_ids', 'pharma_excursion_ids.state'
    )
    def _compute_pharma_transit_state(self):
        for picking in self:
            if not picking.pharma_is_cold_chain:
                picking.pharma_transit_state = 'not_required'
            elif picking.pharma_excursion_ids.filtered(lambda e: e.state in ('open', 'under_investigation')):
                picking.pharma_transit_state = 'excursion_hold'
            elif picking.pharma_reading_ids:
                # If readings have been ingested (manual, file import, or IoT device) and no active excursion
                picking.pharma_transit_state = 'delivered_verified'
            elif picking.pharma_logger_start_time:
                picking.pharma_transit_state = 'logger_started'
            elif not picking.pharma_temp_logger_id:
                picking.pharma_transit_state = 'pending_logger'
            else:
                picking.pharma_transit_state = 'pending_logger'

    @api.depends('pharma_reading_ids', 'pharma_excursion_ids')
    def _compute_cold_chain_counts(self):
        for picking in self:
            picking.pharma_reading_count = len(picking.pharma_reading_ids)
            picking.pharma_excursion_count = len(picking.pharma_excursion_ids)

    @api.depends('pharma_reading_ids', 'pharma_reading_ids.value')
    def _compute_transit_thermal_summary(self):
        for picking in self:
            readings = picking.pharma_reading_ids
            temps = [r.value for r in readings if r.value is not False]
            if temps:
                picking.pharma_transit_min_temp = min(temps)
                picking.pharma_transit_max_temp = max(temps)
                picking.pharma_transit_mkt = self._calculate_haynes_mkt(temps)
            else:
                picking.pharma_transit_min_temp = 0.0
                picking.pharma_transit_max_temp = 0.0
                picking.pharma_transit_mkt = 0.0

    @staticmethod
    def _calculate_haynes_mkt(temps):
        if not temps:
            return 0.0
        tk_list = [t + 273.15 for t in temps if (t + 273.15) > 0]
        if not tk_list:
            return 0.0
        dhr = 10000.0
        try:
            sum_exp = sum(math.exp(-dhr / tk) for tk in tk_list) / len(tk_list)
            if sum_exp <= 0:
                return 0.0
            mkt_k = dhr / (-math.log(sum_exp))
            return round(mkt_k - 273.15, 2)
        except (ValueError, ZeroDivisionError, OverflowError):
            return 0.0

    def action_start_transit_logger(self):
        """Dispatches logger with the shipment, verifying calibration validity first."""
        self.ensure_one()
        if self.state in ('done', 'cancel') and not (
            hasattr(self, '_pharma_on_the_road') and self._pharma_on_the_road()
        ):
            raise UserError(self.env._(
                "Cannot start a transit logger on a %(state)s transfer.",
                state=self.state,
            ))
        if not self.pharma_temp_logger_id:
            raise UserError(self.env._(
                "Please assign a Transit Temperature Logger to this shipment before starting monitoring."
            ))
        # Enforce calibration check
        self.pharma_temp_logger_id._pharma_check_logger_calibration()
        self.write({
            'pharma_logger_start_time': fields.Datetime.now(),
            'pharma_transit_state': 'logger_started',
        })
        self.message_post(body=self.env._(
            "Cold chain transit monitoring initiated. Logger %(logger)s (SN: %(sn)s) activated and packed with goods.",
            logger=self.pharma_temp_logger_id.name,
            sn=self.pharma_temp_logger_id.serial_no or 'N/A'
        ))

    def _get_or_create_transit_monitoring_point(self):
        """Finds or creates a dedicated monitoring point for this specific transfer."""
        self.ensure_one()
        code = f"TRN-{self.id}"
        point = self.env['pharma.cold.monitoring.point'].search([
            ('code', '=', code),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        if not point:
            # Resolve storage category from the cold chain products on this transfer
            cold_move = self.move_ids.filtered(
                lambda m: m.product_id.product_tmpl_id.pharma_cold_chain
                or (m.product_id.storage_category_id and m.product_id.storage_category_id.pharma_is_cold_chain)
            )[:1]
            storage_cat = cold_move.product_id.storage_category_id if cold_move else False
            point = self.env['pharma.cold.monitoring.point'].sudo().create({
                'name': f"MP - {self.name}",
                'code': code,
                'point_type': 'transit',
                'picking_id': self.id,
                'transit_status': 'open',
                'company_id': self.company_id.id,
                'logger_id': self.pharma_temp_logger_id.id if self.pharma_temp_logger_id else False,
                'storage_category_id': storage_cat.id if storage_cat else False,
            })
        else:
            update_vals = {}
            if not point.picking_id:
                update_vals['picking_id'] = self.id
            if self.pharma_temp_logger_id and point.logger_id != self.pharma_temp_logger_id:
                update_vals['logger_id'] = self.pharma_temp_logger_id.id
            if not point.storage_category_id:
                cold_move = self.move_ids.filtered(
                    lambda m: m.product_id.product_tmpl_id.pharma_cold_chain
                    or (m.product_id.storage_category_id and m.product_id.storage_category_id.pharma_is_cold_chain)
                )[:1]
                if cold_move and cold_move.product_id.storage_category_id:
                    update_vals['storage_category_id'] = cold_move.product_id.storage_category_id.id
            if update_vals:
                point.sudo().write(update_vals)
        return point

    def action_stop_transit_logger(self):
        """Opens the logger import wizard to ingest and verify transit measurements at destination."""
        self.ensure_one()
        if self.state in ('done', 'cancel') and not (
            hasattr(self, '_pharma_on_the_road') and self._pharma_on_the_road()
        ):
            raise UserError(self.env._(
                "Transfer '%s' is already closed. Logger data cannot be uploaded after completion.",
                self.name,
            ))
        point = self._get_or_create_transit_monitoring_point()
        return {
            'name': self.env._('Upload Transit Logger File'),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.cold.reading.import.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_picking_id': self.id,
                'default_point_id': point.id,
                'default_logger_id': self.pharma_temp_logger_id.id if self.pharma_temp_logger_id else point.logger_id.id,
            },
        }

    def action_view_transit_readings(self):
        self.ensure_one()
        point = self._get_or_create_transit_monitoring_point()
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_cold_chain.pharma_temperature_reading_action')
        action['domain'] = [('picking_id', '=', self.id)]
        ctx = {
            'default_picking_id': self.id,
            'default_point_id': point.id,
            'default_logger_id': self.pharma_temp_logger_id.id if self.pharma_temp_logger_id else point.logger_id.id,
        }
        if self.state in ('done', 'cancel') or self.pharma_logger_stop_time:
            ctx.update({'create': False, 'edit': False, 'delete': False})
        action['context'] = ctx
        return action

    def action_view_transit_excursions(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_cold_chain.pharma_cold_excursion_action')
        action['domain'] = [('picking_id', '=', self.id)]
        action['context'] = {'default_picking_id': self.id}
        return action

    def action_view_batch_cold_chain_history(self):
        """Stage 4 Hook: queries full thermal trace and excursion history for batches on return transfers."""
        self.ensure_one()
        lots = self.move_line_ids.mapped('lot_id')
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_cold_chain.pharma_cold_excursion_action')
        action['name'] = self.env._('Batch Thermal History (Returns & Recalls)')
        action['domain'] = [('hold_line_ids.lot_id', 'in', lots.ids)]
        return action

    def action_print_shipment_cold_chain_report(self):
        self.ensure_one()
        return self.env.ref('pharma_cold_chain.action_report_cold_chain_shipment').report_action(self)

    def _check_cold_chain_compliance_gate(self, action_method='button_validate'):
        """Enforce cold chain compliance checks before packing or validating transfers."""
        for picking in self:
            if picking.picking_type_code != 'incoming':
                self._check_temperature_hold_stock(picking)
            if picking.pharma_is_cold_chain:
                skip_pre_dispatch_checks = (
                    bool(picking.return_id)
                    or (
                        action_method == 'button_validate'
                        and bool(getattr(picking, 'pharma_shipment_id', False))
                    )
                )
                # 1. Require a calibrated temperature logger to be assigned
                if not skip_pre_dispatch_checks and not picking.pharma_temp_logger_id:
                    raise UserError(picking.env._(
                        "Cold Chain Compliance Gate Violation: Transfer '%(name)s' moves temperature-controlled products, "
                        "but no Transit Temperature Logger has been assigned.\n\n"
                        "Please assign a calibrated logger under the Cold Chain Transit tab before proceeding.",
                        name=picking.name
                    ))

                # 2. Require transit temperature readings for outgoing deliveries
                if not skip_pre_dispatch_checks and picking.picking_type_code == 'outgoing' and not picking.pharma_reading_ids:
                    raise UserError(picking.env._(
                        "Cold Chain Compliance Gate Violation: Transfer '%(name)s' has no transit temperature readings.\n\n"
                        "Please start the transit logger and upload/record temperature readings before validating.",
                        name=picking.name
                    ))

                # 3. Block if an excursion is active
                open_excursions = picking.pharma_excursion_ids.filtered(lambda e: e.state in ('open', 'under_investigation'))
                if open_excursions:
                    raise UserError(picking.env._(
                        "Cold Chain Compliance Gate Violation: Transfer '%(name)s' is ON HOLD due to temperature excursion(s): %(excursions)s.\n\n"
                        "In compliance with GDP regulations, QA must investigate the excursion, assess stability data, "
                        "and release the hold before delivery can be completed.",
                        name=picking.name,
                        excursions=', '.join(open_excursions.mapped('name'))
                    ))

                # 4. Analyse transit readings for excursions/out-of-range, alert levels, and logger interval gaps
                if not skip_pre_dispatch_checks and picking.picking_type_code == 'outgoing' and not is_skip_transit_warning():
                    warnings = self._analyze_transit_readings(picking)
                    if warnings:
                        wizard = self.env['pharma.cold.transit.warning.wizard'].create({
                            'picking_id': picking.id,
                            'warning_message': '\n'.join(f"• {w}" for w in warnings),
                            'action_method': action_method,
                        })
                        return {
                            'name': self.env._('Cold Chain Transit Reading Warning'),
                            'type': 'ir.actions.act_window',
                            'res_model': 'pharma.cold.transit.warning.wizard',
                            'res_id': wizard.id,
                            'view_mode': 'form',
                            'target': 'new',
                        }
        return False

    def _stop_transit_logger_monitoring(self):
        """Record Logger Stopped At timestamp and close transit monitoring points."""
        MonitoringPoint = self.env['pharma.cold.monitoring.point'].sudo()
        for picking in self:
            if picking.pharma_is_cold_chain and picking.pharma_logger_start_time and not picking.pharma_logger_stop_time:
                picking.pharma_logger_stop_time = picking.date_done or fields.Datetime.now()
            transit_points = MonitoringPoint.search([
                '|', ('picking_id', '=', picking.id), ('code', '=', f"TRN-{picking.id}"),
                ('point_type', '=', 'transit'),
                ('transit_status', '!=', 'close'),
            ])
            if transit_points:
                transit_points.write({'transit_status': 'close'})

    def action_put_in_pack(self):
        """Enforce cold chain compliance gating before putting items in a pack and stop transit logger."""
        if not is_qa_disposition():
            warning_action = self._check_cold_chain_compliance_gate(action_method='action_put_in_pack')
            if warning_action:
                return warning_action
        res = super().action_put_in_pack()
        if not is_qa_disposition():
            self._stop_transit_logger_monitoring()
        return res

    def button_validate(self):
        """Enforces cold chain gating before allowing transfer validation."""
        if is_qa_disposition():
            return super().button_validate()

        warning_action = self._check_cold_chain_compliance_gate()
        if warning_action:
            return warning_action
        res = super().button_validate()
        self.filtered(lambda p: p.state == 'done')._stop_transit_logger_monitoring()
        return res

    def _action_done(self):
        if not is_qa_disposition():
            for picking in self:
                if picking.picking_type_code != 'incoming':
                    self._check_temperature_hold_stock(picking)
        return super()._action_done()

    @staticmethod
    def _analyze_transit_readings(picking):
        """Inspect transit readings for out-of-range/excursions, alert levels, and interval gaps."""
        warnings = []
        readings = picking.pharma_reading_ids.sorted(key=lambda r: (r.read_on, r.id))
        if not readings:
            return warnings

        out_of_range = readings.filtered(lambda r: r.status == 'out_of_range')
        if picking.pharma_excursion_ids or out_of_range:
            warnings.append(picking.env._(
                "Excursions / Out-of-Range Readings: %(exc_count)d excursion(s) and %(oor_count)d out-of-range reading(s) detected.",
                exc_count=len(picking.pharma_excursion_ids),
                oor_count=len(out_of_range),
            ))

        alerts = readings.filtered(lambda r: r.status == 'alert')
        if alerts:
            warnings.append(picking.env._(
                "Alert Level Readings: %(count)d reading(s) entered the early-warning alert band.",
                count=len(alerts),
            ))

        logger_interval = picking.pharma_temp_logger_id.pharma_logger_interval_min or 15
        gap_details = []
        prev = None
        for reading in readings:
            if prev and prev.read_on and reading.read_on:
                gap_mins = (reading.read_on - prev.read_on).total_seconds() / 60.0
                if gap_mins > logger_interval:
                    gap_details.append(f"{prev.read_on.strftime('%H:%M')} → {reading.read_on.strftime('%H:%M')} ({gap_mins:.1f} min)")
            prev = reading
        if gap_details:
            warnings.append(picking.env._(
                "Reading Interval Gaps (> %(interval)d min logger interval): %(gaps)s.",
                interval=logger_interval,
                gaps=', '.join(gap_details),
            ))
        return warnings

    @staticmethod
    def _check_temperature_hold_stock(picking):
        """Block outgoing deliveries from Temperature Hold locations or breached lot-locations on active hold."""
        HoldLine = picking.env['pharma.cold.hold.line']
        lot_ids = picking.move_line_ids.mapped('lot_id').ids
        active_holds = HoldLine.search([
            ('lot_id', 'in', lot_ids),
            ('state', '=', 'held'),
        ]) if lot_ids else HoldLine

        for line in picking.move_line_ids:
            if line.location_id.pharma_is_temperature_hold:
                raise UserError(picking.env._(
                    "Cold Chain Hold Violation: Cannot deliver '%(product)s' (Lot %(lot)s) from "
                    "Temperature Hold location '%(location)s'.\n\n"
                    "QA must investigate and release the excursion before this stock can be sold.",
                    product=line.product_id.display_name,
                    lot=line.lot_id.name or 'N/A',
                    location=line.location_id.complete_name,
                ))
            if line.lot_id and active_holds:
                matching_hold = active_holds.filtered(
                    lambda h: h.lot_id == line.lot_id
                    and line.location_id in (h.source_location_id, h.hold_location_id)
                )
                if matching_hold:
                    excursion_names = ', '.join(matching_hold.mapped('excursion_id.name'))
                    raise UserError(picking.env._(
                        "Cold Chain Hold Violation: Lot '%(lot)s' (%(product)s) from '%(location)s' "
                        "is currently on Temperature Hold due to excursion(s): %(excursions)s.\n\n"
                        "QA must complete stability evaluation and release the hold before delivery.",
                        lot=line.lot_id.name,
                        product=line.product_id.display_name,
                        location=line.location_id.complete_name,
                        excursions=excursion_names,
                    ))

    @staticmethod
    def _check_pharma_storage_class(picking):
        """Block move lines landing in wrong storage area, but allow Temperature Hold destinations."""
        if is_qa_disposition():
            return

        for line in picking.move_line_ids:
            destination = line.location_dest_id
            if destination.pharma_is_temperature_hold:
                continue

            required = line.product_id.storage_category_id
            if not required or destination.usage != 'internal':
                continue
            if required not in destination._pharma_storage_categories():
                raise UserError(picking.env._(
                    "GMP Violation: %(product)s requires storage class "
                    "'%(required)s', but '%(location)s' does not provide it.\n\n"
                    "Move the line to a location under the %(required)s area, or "
                    "correct the Storage Class on the product.",
                    product=line.product_id.display_name,
                    required=required.name,
                    location=destination.complete_name,
                ))


class StockMove(models.Model):
    """Exclude Temperature Hold locations when checking availability or reserving outgoing deliveries."""
    _inherit = 'stock.move'

    def _pharma_exclude_temp_hold(self):
        self.ensure_one()
        return not is_qa_disposition() and not self.location_id.pharma_is_temperature_hold

    def _action_done(self, cancel_backorder=False):
        if not is_qa_disposition():
            for move in self:
                if move.location_id.usage == 'internal' and move.location_id.pharma_is_temperature_hold:
                    raise UserError(self.env._(
                        "Cold Chain Hold Violation: Cannot consume or move '%(product)s' from "
                        "Temperature Hold location '%(location)s' outside QA disposition.",
                        product=move.product_id.display_name,
                        location=move.location_id.complete_name,
                    ))
                hold_mls = move.move_line_ids.filtered(
                    lambda ml: ml.quantity > 0
                    and ml.location_id.usage == 'internal'
                    and ml.location_id.pharma_is_temperature_hold
                )
                if hold_mls:
                    raise UserError(self.env._(
                        "Cold Chain Hold Violation: Cannot consume or move '%(product)s' from "
                        "Temperature Hold location '%(location)s' outside QA disposition.",
                        product=move.product_id.display_name,
                        location=hold_mls[0].location_id.complete_name,
                    ))
        return super()._action_done(cancel_backorder=cancel_backorder)

    def _action_assign(self, force_qty=False):
        hold_excluded = self.filtered(lambda m: m._pharma_exclude_temp_hold())
        other = self - hold_excluded
        res = True
        if hold_excluded:
            with exclude_temp_hold(True):
                res = super(StockMove, hold_excluded)._action_assign(force_qty=force_qty)
        if other:
            with exclude_temp_hold(False):
                res = super(StockMove, other)._action_assign(force_qty=force_qty)
        return res

    def _update_reserved_quantity_vals(self, need, location_id, lot_id=None, package_id=None,
                                       owner_id=None, strict=True):
        with exclude_temp_hold(self._pharma_exclude_temp_hold()):
            return super()._update_reserved_quantity_vals(
                need, location_id, lot_id=lot_id, package_id=package_id, owner_id=owner_id, strict=strict,
            )

    def _get_available_quantity(self, location_id, lot_id=None, package_id=None, owner_id=None,
                                strict=False, allow_negative=False):
        with exclude_temp_hold(self._pharma_exclude_temp_hold()):
            return super()._get_available_quantity(
                location_id, lot_id=lot_id, package_id=package_id, owner_id=owner_id,
                strict=strict, allow_negative=allow_negative,
            )


class StockQuant(models.Model):
    """Filter out quants in Temperature Hold locations during delivery stock gathering."""
    _inherit = 'stock.quant'

    def _get_gather_domain(self, product_id, location_id, lot_id=None, package_id=None,
                           owner_id=None, strict=False):
        domain = super()._get_gather_domain(
            product_id, location_id, lot_id=lot_id, package_id=package_id,
            owner_id=owner_id, strict=strict,
        )
        if is_exclude_temp_hold():
            domain &= Domain('location_id.pharma_is_temperature_hold', '=', False)
        return domain
