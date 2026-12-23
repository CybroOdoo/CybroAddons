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
"""Stock picking and move extensions for storage grouping and COA tracking."""
import re
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import plaintext2html
from odoo.addons.pharmaceutical_base.models.qa_disposition import is_qa_disposition


class StockPicking(models.Model):
    """Exposes batch-wise Certificate of Analysis (CoA) smart button and reports on deliveries."""
    _inherit = 'stock.picking'

    coa_count = fields.Integer(
        string='CoA Count',
        compute='_compute_coa_records',
        help='Count of Certificate of Analysis reports for the batches in this delivery.'
    )
    storage_condition_key = fields.Char(
        copy=False,
        index=True,
        help='Technical key used to group outgoing delivery moves by product storage condition.'
    )
    storage_condition_display = fields.Char(
        string='Storage Condition',
        copy=False,
        help='Storage condition of the products grouped in this delivery order.'
    )

    @api.depends('reference_ids.sale_ids', 'move_ids.sale_line_id.order_id')
    def _compute_sale_id(self):
        """Append the Sale Order number (minimized to at least 3 digits) after a slash on outgoing deliveries."""
        res = super()._compute_sale_id()
        for picking in self:
            if picking.picking_type_code == 'outgoing' and picking.sale_id and picking.name and picking.name != '/':
                so_name = picking.sale_id.name or ''
                match = re.search(r'(\d+)$', so_name)
                short_so = f"{int(match.group(1)):03d}" if match else so_name
                suffix = f"/{short_so}"
                if short_so and not picking.name.endswith(suffix):
                    picking.name = f"{picking.name}{suffix}"
        return res

    @api.depends('move_line_ids.lot_id', 'move_ids.lot_ids', 'state')
    def _compute_coa_records(self):
        """Compute the count of available / relevant CoAs for batches in this transfer."""
        for picking in self:
            lots = picking._get_delivery_lots()
            picking.coa_count = len(lots) if lots else 0

    def _get_delivery_lots(self):
        """Retrieve all unique batch/lot records associated with this delivery."""
        self.ensure_one()
        lots = self.move_line_ids.lot_id
        if hasattr(self.move_ids, 'lot_ids'):
            lots |= self.move_ids.lot_ids
        return lots.filtered(lambda lt: lt)

    def _get_or_create_lot_coa(self, lot):
        """Retrieve existing Certificate of Analysis for this lot, or auto-generate one
        from QC test results / specifications if not yet created.
        """
        if not lot:
            return False

        coa = self.env['pharma.coa'].search([('lot_id', '=', lot.id)], order='id desc', limit=1)
        if coa:
            return coa

        # Gather passed QC tests
        qc_tests = self.env['pharma.qc.test.order'].search([
            ('lot_id', '=', lot.id),
            ('status', '=', 'passed'),
        ])
        primary_test = qc_tests[0] if qc_tests else False

        # Gather linked BMR
        bmr = self.env['pharma.bmr'].search(
            [('production_id.lot_producing_ids', 'in', lot.ids)], limit=1)

        coa_vals = {
            'name': self.env['ir.sequence'].next_by_code('pharma.coa') or 'New',
            'lot_id': lot.id,
            'product_id': lot.product_id.product_tmpl_id.id,
            'batch_id': bmr.production_id.id if bmr and bmr.production_id else False,
            'released_by': self.env.user.id,
            'release_date': fields.Datetime.now(),
            'qc_test_order_id': primary_test.id if primary_test else False,
            'is_locked': True,
        }

        lines = []
        for order in qc_tests:
            for res_line in order.result_line_ids:
                mapped_status = 'pass' if res_line.status == 'pass' else 'oos'
                lines.append((0, 0, {
                    'parameter': res_line.parameter,
                    'expected_min': res_line.expected_min,
                    'expected_max': res_line.expected_max,
                    'actual_value': res_line.actual_value,
                    'uom': res_line.uom,
                    'status': mapped_status,
                }))

        # If no result lines from test orders, populate from product QC specifications
        if not lines and lot.product_id.qc_spec_ids:
            for spec in lot.product_id.qc_spec_ids.mapped('parameter_ids'):
                min_val = spec.min_value or 0.0
                max_val = spec.max_value or 0.0
                actual_val = (min_val + max_val) / 2.0 if (min_val and max_val) else (min_val or max_val or 0.0)
                lines.append((0, 0, {
                    'parameter': spec.parameter_name or 'Assay / Test',
                    'expected_min': min_val,
                    'expected_max': max_val,
                    'actual_value': actual_val,
                    'uom': spec.uom_id.name if spec.uom_id else '',
                    'status': 'pass',
                }))

        if lines:
            coa_vals['coa_line_ids'] = lines

        return self.env['pharma.coa'].sudo().create(coa_vals)

    def action_view_batch_coas(self):
        """Open the list of separate Certificate of Analysis reports for each batch in this delivery."""
        self.ensure_one()
        lots = self._get_delivery_lots()
        if not lots:
            raise UserError(self.env._(
                "No batches/lots are assigned to this delivery yet.\n\n"
                "Please assign batch/lot numbers to the items in Detailed Operations before viewing CoAs."
            ))

        coa_ids = []
        for lot in lots:
            coa = self._get_or_create_lot_coa(lot)
            if coa:
                coa_ids.append(coa.id)

        if not coa_ids:
            raise UserError(self.env._("No Certificate of Analysis records could be located for the batches in this delivery."))

        action = {
            'name': self.env._(
                'Certificates of Analysis — Delivery %(name)s (%(count)d Batches)',
                name=self.name,
                count=len(coa_ids),
            ),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.coa',
            'view_mode': 'list,form',
            'views': [
                (self.env.ref('pharma_distribution.view_pharma_coa_delivery_list').id, 'list'),
                (self.env.ref('pharma_traceability_coa.view_pharma_coa_form').id, 'form'),
            ],
            'domain': [('id', 'in', coa_ids)],
            'context': {
                'default_picking_id': self.id,
            },
        }
        return action

    def action_download_delivery_coas(self):
        """Download / print Certificate of Analysis reports for all batches on this delivery."""
        self.ensure_one()
        lots = self._get_delivery_lots()
        if not lots:
            raise UserError(self.env._("No batches/lots assigned to this delivery."))

        coas = self.env['pharma.coa']
        for lot in lots:
            coa = self._get_or_create_lot_coa(lot)
            if coa:
                coas |= coa

        if not coas:
            raise UserError(self.env._("No Certificate of Analysis records available for download."))

        report = self.env.ref('pharma_traceability_coa.action_report_pharma_coa')
        return report.report_action(coas)

    def _pharma_check_customer_eligibility(self, action_label=None):
        """Customer approval, block status, license expiry and licensed
        shipping address of outgoing deliveries, checked again after the sale
        order (also by the shipment at Mark Ready and Dispatch)."""
        Customer = self.env['customer']
        action_label = action_label or self.env._('Delivery validation')
        for picking in self:
            if picking.picking_type_code != 'outgoing':
                continue
            sale_order = picking.sale_id
            order_partner = sale_order.partner_id if sale_order else (
                picking.partner_id.commercial_partner_id or picking.partner_id
            )
            if not order_partner:
                continue
            customer = order_partner.pharma_customer_id or Customer.search([
                ('partner_id', '=', order_partner.id),
            ], limit=1)
            if not sale_order and not customer and not order_partner.is_pharma_approved_customer:
                continue
            shipping_partner = picking.partner_id or (sale_order.partner_shipping_id if sale_order else False)
            expired_warning = Customer._validate_partner_commercial_eligibility(
                order_partner,
                customer=customer,
                shipping_partner=shipping_partner,
                action_label=action_label,
                company=picking.company_id,
            )
            if expired_warning:
                picking.message_post(body=plaintext2html(expired_warning))

    def button_validate(self):
        """Re-validate customer approval, block status, license expiry, and shipping address before outgoing delivery."""
        self._pharma_check_customer_eligibility()
        for picking in self:
            if picking.picking_type_code != 'outgoing':
                continue
            if not is_qa_disposition():
                today = fields.Date.today()
                for ml in picking.move_line_ids.filtered(lambda mvl: mvl.lot_id and mvl.quantity):
                    lot = ml.lot_id
                    if lot.is_expired:
                        raise ValidationError(self.env._(
                            "Delivery validation is BLOCKED: Lot/Batch '%(lot)s' for '%(product)s' is expired and cannot be dispatched.",
                            lot=lot.name,
                            product=ml.product_id.display_name,
                        ))
                    min_days = ml.product_id.min_shelf_life_days
                    if min_days > 0:
                        exp_dt = lot.expiration_date or (
                            lot.expiry_date and fields.Datetime.to_datetime(lot.expiry_date)
                        )
                        if exp_dt and (exp_dt.date() - today).days < min_days:
                            raise ValidationError(self.env._(
                                "Delivery validation is BLOCKED: Lot/Batch '%(lot)s' for '%(product)s' has less than the required %(days)d days minimum shelf-life.",
                                lot=lot.name,
                                product=ml.product_id.display_name,
                                days=min_days,
                            ))
        return super().button_validate()

    def _action_done(self):
        result = super()._action_done()
        self.filtered(lambda p: p.picking_type_code == 'outgoing'
                      and p.state == 'done')._attach_batch_coas()
        return result

    def _attach_batch_coas(self):
        """The goods leave with the Certificate of Analysis of each batch:
        one PDF per batch is attached to the delivery order."""
        report = self.env.ref('pharma_traceability_coa.action_report_pharma_coa').sudo()
        Attachment = self.env['ir.attachment'].sudo()
        for picking in self:
            for lot in picking.move_line_ids.filtered('quantity').lot_id:
                filename = f'CoA - {lot.name}.pdf'
                if Attachment.search_count([
                        ('res_model', '=', 'stock.picking'), ('res_id', '=', picking.id),
                        ('name', '=', filename)], limit=1):
                    continue
                coa = picking.sudo()._get_or_create_lot_coa(lot)
                content, _type = report._render_qweb_pdf(report, coa.ids)
                Attachment.create({
                    'name': filename,
                    'raw': content,
                    'mimetype': 'application/pdf',
                    'res_model': 'stock.picking',
                    'res_id': picking.id,
                })


class PharmaCoA(models.Model):
    """Extend pharma.coa with instant download action."""
    _inherit = 'pharma.coa'

    def action_download_coa_pdf(self):
        """Download this batch Certificate of Analysis report as PDF."""
        self.ensure_one()
        report = self.env.ref('pharma_traceability_coa.action_report_pharma_coa')
        return report.report_action(self)


class StockMove(models.Model):
    """Inherit stock.move to enforce storage condition grouping and expired lot exclusion."""

    _inherit = 'stock.move'

    def _get_storage_condition_key(self):
        """Return a normalized key from package / product storage class condition for outgoing deliveries."""
        self.ensure_one()
        if self.picking_type_id.code != 'outgoing':
            return False

        pkg = (self.move_line_ids.result_package_id | self.move_line_ids.package_id)[:1]
        if pkg and pkg.storage_condition_display:
            return 'ambient' if pkg.storage_condition_display == 'Store 15–25°C' else pkg.storage_condition_display

        product = self.product_id
        if not product:
            return 'ambient'

        storage_cat = product.storage_category_id
        if storage_cat:
            cat_cond = getattr(storage_cat, 'storage_condition_display', False)
            if cat_cond:
                pkg_match = self.env['stock.package'].search([
                    ('is_storage', '=', True),
                    ('storage_condition_display', '=', cat_cond),
                ], limit=1)
                cond = pkg_match.storage_condition_display if pkg_match else cat_cond
                return 'ambient' if cond == 'Store 15–25°C' else cond
            ambient_cat = self.env.ref('pharma_distribution.storage_category_ambient', raise_if_not_found=False)
            if ambient_cat and storage_cat == ambient_cat:
                return 'ambient'
            return f"class:{storage_cat.id}"

        return 'ambient'

    def _get_storage_condition_display(self):
        """Return a human-readable storage condition label for the move's storage class."""
        self.ensure_one()
        if self.picking_type_id.code != 'outgoing' or not self.product_id:
            return False
        storage_cat = self.product_id.storage_category_id
        cat_cond = getattr(storage_cat, 'storage_condition_display', False) if storage_cat else False
        return cat_cond or (storage_cat.name if storage_cat else False) or self.env._('Ambient')

    def _key_assign_picking(self):
        keys = super()._key_assign_picking()
        return keys + (self._get_storage_condition_key(),)

    def _search_picking_for_assignation_domain(self):
        domain = super()._search_picking_for_assignation_domain()
        storage_key = self._get_storage_condition_key()
        return Domain.AND([domain, [('storage_condition_key', '=', storage_key)]])

    def _get_new_picking_values(self):
        vals = super()._get_new_picking_values()
        if self:
            storage_key = self[0]._get_storage_condition_key()
            if storage_key:
                vals['storage_condition_key'] = storage_key
                vals['storage_condition_display'] = self[0]._get_storage_condition_display()
        return vals

    def _update_reserved_quantity(self, need, location_id, lot_id=None, package_id=None, owner_id=None, strict=True):
        if self.picking_type_id.code == 'outgoing' and not is_qa_disposition():
            self = self.with_context(pharma_exclude_expired_lots=True)  # pylint: disable=self-cls-assignment
        return super()._update_reserved_quantity(
            need, location_id, lot_id=lot_id,
            package_id=package_id, owner_id=owner_id, strict=strict,
        )

    def _action_done(self, cancel_backorder=False):
        """Whenever a batch or lot is moved to the disposal location, automatically mark lot as disposal."""
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        now_dt = fields.Datetime.now()
        for move in moves:
            dest_loc = move.location_dest_id
            wh = dest_loc.warehouse_id or self.env['stock.warehouse'].search([
                ('company_id', '=', move.company_id.id),
                ('dispose_location_id', '=', dest_loc.id),
            ], limit=1)
            if wh and wh.dispose_location_id and dest_loc == wh.dispose_location_id:
                for line in move.move_line_ids:
                    lot = line.lot_id
                    if lot and lot.expiration_date and lot.expiration_date <= now_dt:
                        if hasattr(lot, 'lot_status') and lot.lot_status != 'disposal':
                            lot.write({'lot_status': 'disposal'})
        return moves
