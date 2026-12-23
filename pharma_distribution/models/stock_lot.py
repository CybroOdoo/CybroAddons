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
"""Stock lot and quant extensions for expiry tracking and automated disposal."""
import logging
from markupsafe import Markup
from odoo import api, fields, models
from odoo.addons.pharmaceutical_base.models.qa_disposition import qa_disposition

_logger = logging.getLogger(__name__)


class StockLot(models.Model):
    """Extends stock.lot to support automated quarantine/disposal transfer upon expiry and ribbon display."""
    _inherit = 'stock.lot'

    lot_status = fields.Selection(
        selection_add=[('disposal', 'Disposal')],
        ondelete={'disposal': 'set default'},
    )

    is_expired = fields.Boolean(
        compute='_compute_is_expired',
        search='_search_is_expired',
        help='Indicates whether this lot has reached or exceeded its expiration date.',
    )
    has_stock_to_dispose = fields.Boolean(
        string='Has Stock to Dispose',
        compute='_compute_has_stock_to_dispose',
        search='_search_has_stock_to_dispose',
        help='True if there is on-hand inventory in non-disposal internal locations.',
    )

    @api.depends('expiration_date', 'expiry_date')
    def _compute_is_expired(self):
        """Determine expiry from expiration_date (or expiry_date fallback) on stock.lot."""
        now_dt = fields.Datetime.now()
        for lot in self:
            exp_dt = lot.expiration_date or (
                lot.expiry_date and fields.Datetime.to_datetime(lot.expiry_date)
            )
            lot.is_expired = bool(exp_dt and exp_dt <= now_dt)

    def _search_is_expired(self, operator, value):
        now_dt = fields.Datetime.now()
        today = fields.Date.today()
        if operator == '=':
            is_true = bool(value)
        elif operator in ('!=', '<>'):
            is_true = not bool(value)
        elif operator == 'in':
            is_true = bool(value) and (True in value)
        elif operator == 'not in':
            is_true = not (bool(value) and (True in value))
        else:
            return NotImplemented

        if is_true:
            return [
                '|',
                '&', ('expiration_date', '!=', False), ('expiration_date', '<=', now_dt),
                '&', ('expiry_date', '!=', False), ('expiry_date', '<=', today),
            ]
        return [
            '|', ('expiration_date', '=', False), ('expiration_date', '>', now_dt),
            '|', ('expiry_date', '=', False), ('expiry_date', '>', today),
        ]

    def _compute_has_stock_to_dispose(self):
        Quant = self.env['stock.quant']
        for lot in self:
            is_disposable = lot.is_expired or getattr(lot, 'lot_status', False) == 'disposal'
            if not is_disposable:
                lot.has_stock_to_dispose = False
                continue
            quants = Quant.search([
                ('lot_id', '=', lot.id),
                ('location_id.usage', '=', 'internal'),
                ('quantity', '>', 0),
            ])
            has_pending = False
            for quant in quants:
                wh = quant.location_id.warehouse_id or self.env['stock.warehouse'].search([
                    ('company_id', '=', (lot.company_id or self.env.company).id)
                ], limit=1)
                dest_loc = wh.dispose_location_id if wh else False
                if not dest_loc or quant.location_id != dest_loc:
                    has_pending = True
                    break
            lot.has_stock_to_dispose = has_pending

    def _search_has_stock_to_dispose(self, operator, value):
        is_true = (operator in ('=', '!=') and value) or (operator == 'in' and True in value)
        if operator in ('!=', '<>'):
            is_true = not is_true

        now_dt = fields.Datetime.now()
        warehouses = self.env['stock.warehouse'].sudo().search([
            ('dispose_location_id', '!=', False)
        ])
        dispose_location_ids = warehouses.mapped('dispose_location_id').ids

        disposable_lots = self.env['stock.lot'].search([
            '|',
            '&', ('expiration_date', '!=', False), ('expiration_date', '<=', now_dt),
            ('lot_status', '=', 'disposal')
        ])
        if not disposable_lots:
            return [('id', 'in', [])] if is_true else [('id', 'not in', [])]

        quants_domain = [
            ('lot_id', 'in', disposable_lots.ids),
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
        ]
        if dispose_location_ids:
            quants_domain.append(('location_id', 'not in', dispose_location_ids))

        pending_lot_ids = self.env['stock.quant'].search(quants_domain).mapped('lot_id').ids
        if is_true:
            return [('id', 'in', pending_lot_ids)]
        return [('id', 'not in', pending_lot_ids)]

    def action_move_to_disposal(self):
        """Action button to manually trigger moving lot stock to the disposal location."""
        self.ensure_one()
        if hasattr(self, 'lot_status') and self.lot_status != 'disposal':
            self.write({'lot_status': 'disposal'})
        return self._action_move_to_disposal()

    def _action_move_to_disposal(self):
        """Move all on-hand stock of this expired or disposed lot in internal locations to the warehouse disposal location."""
        for lot in self:
            is_disposable = lot.is_expired or getattr(lot, 'lot_status', False) == 'disposal'
            if not is_disposable:
                continue

            quants = self.env['stock.quant'].search([
                ('lot_id', '=', lot.id),
                ('location_id.usage', '=', 'internal'),
                ('quantity', '>', 0),
            ])
            if not quants:
                if hasattr(lot, 'lot_status') and lot.lot_status != 'disposal':
                    lot.write({'lot_status': 'disposal'})
                continue

            # Group quants by warehouse, resolving company from each quant first
            quants_by_warehouse = {}
            for quant in quants:
                quant_company = quant.company_id or quant.location_id.company_id or lot.company_id or self.env.company
                wh = quant.location_id.warehouse_id or self.env['stock.warehouse'].search([
                    ('company_id', '=', quant_company.id)
                ], limit=1)
                if not wh:
                    continue
                quants_by_warehouse.setdefault((wh, quant_company), self.env['stock.quant'])
                quants_by_warehouse[(wh, quant_company)] |= quant

            for (wh, company), wh_quants in quants_by_warehouse.items():
                company = wh.company_id or company
                dest_loc = wh.dispose_location_id or wh._get_or_create_dispose_location()
                quants_to_move = wh_quants.filtered(lambda q, loc=dest_loc: q.location_id != loc)
                if not quants_to_move:
                    continue

                # A one-step warehouse keeps its internal type archived.
                PickingType = self.env['stock.picking.type'].with_context(active_test=False)
                picking_type = PickingType.search([
                    ('code', '=', 'internal'),
                    ('warehouse_id', '=', wh.id),
                    ('company_id', '=', company.id),
                ], order='active desc, sequence, id', limit=1) or PickingType.search([
                    ('code', '=', 'internal'),
                    ('company_id', '=', company.id),
                ], order='active desc, sequence, id', limit=1)

                if not picking_type:
                    continue

                qty_by_source = {}
                for q in quants_to_move:
                    qty_by_source[q.location_id] = qty_by_source.get(q.location_id, 0.0) + q.quantity

                source_locations = list(qty_by_source.keys())
                move_vals = []
                for src_loc, qty in qty_by_source.items():
                    if qty <= 0:
                        continue
                    move_vals.append((0, 0, {
                        'product_id': lot.product_id.id,
                        'product_uom_qty': qty,
                        'uom_id': lot.product_id.uom_id.id,
                        'location_id': src_loc.id,
                        'location_dest_id': dest_loc.id,
                        'company_id': company.id,
                    }))

                if not move_vals:
                    continue

                picking = self.env['stock.picking'].create({
                    'picking_type_id': picking_type.id,
                    'location_id': source_locations[0].id,
                    'location_dest_id': dest_loc.id,
                    'company_id': company.id,
                    'origin': self.env._('Expired Disposal: %s', lot.name),
                    'move_ids': move_vals,
                })
                # Server-only flag: the disposal move passes the delivery checks.
                with qa_disposition():
                    picking.action_confirm()

                    uom = lot.product_id.uom_id
                    MoveLine = self.env['stock.move.line']
                    for move in picking.move_ids:
                        move.move_line_ids.unlink()
                        loc_quants = quants_to_move.filtered(lambda q, mv=move: q.location_id == mv.location_id)
                        ml_vals = []
                        for quant in loc_quants:
                            if uom.compare(quant.quantity, 0.0) <= 0:
                                continue
                            pkg = quant.package_id
                            ml_vals.append({
                                'move_id': move.id,
                                'picking_id': picking.id,
                                'product_id': lot.product_id.id,
                                'uom_id': uom.id,
                                'lot_id': lot.id,
                                'package_id': pkg.id if pkg else False,
                                'result_package_id': pkg.id if pkg else False,
                                'owner_id': quant.owner_id.id if quant.owner_id else False,
                                'quantity': quant.quantity,
                                'picked': True,
                                'location_id': move.location_id.id,
                                'location_dest_id': dest_loc.id,
                                'company_id': company.id,
                            })
                        if ml_vals:
                            MoveLine.create(ml_vals)
                        move.picked = True

                    picking._action_done()

                total_moved = sum(qty_by_source.values())
                reason_str = self.env._("expired on %s", lot.expiration_date) if lot.is_expired else self.env._("moved to disposal state")
                lot.message_post(body=Markup(self.env._(
                    "<strong>Product Moved to Disposal:</strong><br/>"
                    "Lot <em>%(lot)s</em> (%(reason)s).<br/>"
                    "Disposed <strong>%(qty)s %(uom)s</strong> to warehouse disposal location <strong>%(dest)s</strong> (Transfer: %(ref)s).<br/>"
                    "On-hand quantity of this lot has been reduced to zero as it cannot be used again."
                )) % {
                    'lot': lot.name,
                    'reason': reason_str,
                    'qty': total_moved,
                    'uom': lot.product_id.uom_id.name,
                    'dest': dest_loc.display_name,
                    'ref': picking.name,
                })

            if hasattr(lot, 'lot_status') and lot.lot_status != 'disposal':
                lot.write({'lot_status': 'disposal'})

    @api.model
    def _sync_expiry_fields(self, vals):
        """Keep expiration_date (Datetime) and expiry_date (Date) synchronized."""
        if 'expiration_date' in vals and 'expiry_date' not in vals:
            exp_dt = fields.Datetime.to_datetime(vals['expiration_date']) if vals['expiration_date'] else False
            vals['expiry_date'] = exp_dt.date() if exp_dt else False
        elif 'expiry_date' in vals and 'expiration_date' not in vals:
            exp_d = fields.Date.to_date(vals['expiry_date']) if vals['expiry_date'] else False
            vals['expiration_date'] = fields.Datetime.to_datetime(exp_d) if exp_d else False
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        """Sync expiry fields on creation and move already-expired lots to disposal."""
        synced_list = [self._sync_expiry_fields(dict(vals)) for vals in vals_list]
        lots = super().create(synced_list)
        for lot in lots:
            if lot.is_expired or getattr(lot, 'lot_status', False) == 'disposal':
                lot._action_move_to_disposal()
        return lots

    def write(self, vals):
        """Sync expiry fields on write and move newly expired or disposal lots."""
        vals = self._sync_expiry_fields(dict(vals))
        res = super().write(vals)
        if 'expiration_date' in vals or 'expiry_date' in vals or vals.get('lot_status') == 'disposal':
            for lot in self:
                if lot.is_expired or getattr(lot, 'lot_status', False) == 'disposal':
                    lot._action_move_to_disposal()
        return res

    @api.model
    def _cron_move_expired_lots_to_disposal(self):
        """Cron job to periodically find all expired lots with stock in internal locations and move them to disposal."""
        now_dt = fields.Datetime.now()
        today = fields.Date.today()
        expired_lots = self.search([
            '|',
            '&', ('expiration_date', '!=', False), ('expiration_date', '<=', now_dt),
            '&', ('expiry_date', '!=', False), ('expiry_date', '<=', today),
        ])
        for lot in expired_lots:
            try:
                with self.env.cr.savepoint():
                    lot._action_move_to_disposal()
            except Exception as exc:
                _logger.exception(
                    "Failed to move expired lot %s (ID %s) to disposal: %s",
                    lot.name, lot.id, exc,
                )


class StockQuant(models.Model):
    """Inherit stock.quant to exclude expired or short-shelf-life lots during reservation."""

    _inherit = 'stock.quant'

    def _gather(self, product_id, location_id, lot_id=None, package_id=None, owner_id=None, strict=False, qty=0):
        """Exclude expired lots and lots below minimum shelf-life when reserving for outgoing deliveries."""
        quants = super()._gather(
            product_id, location_id, lot_id=lot_id, package_id=package_id,
            owner_id=owner_id, strict=strict, qty=qty,
        )
        if not self.env.context.get('pharma_exclude_expired_lots') or not quants:
            return quants
        today = fields.Date.today()
        min_days = product_id.min_shelf_life_days if product_id else 0

        def _is_lot_eligible(quant):
            lot = quant.lot_id
            if not lot:
                return True
            if lot.is_expired:
                return False
            if min_days > 0:
                exp_dt = lot.expiration_date or (
                    lot.expiry_date and fields.Datetime.to_datetime(lot.expiry_date)
                )
                if exp_dt and (exp_dt.date() - today).days < min_days:
                    return False
            return True

        return quants.filtered(_is_lot_eligible)
