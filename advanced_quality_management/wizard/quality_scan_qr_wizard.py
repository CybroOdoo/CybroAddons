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
from odoo import models, fields
from odoo.exceptions import UserError


class QualityScanQrWizard(models.TransientModel):
    _name = 'quality.scan.qr.wizard'
    _description = 'Scan Barcode or QR Code for Quality Check'

    scanned_code = fields.Char(
        string='Scan Barcode/QR Code', required=True,
        help='The barcode or QR code string scanned from a product or Manufacturing Order document.'
    )
    picking_id = fields.Many2one('stock.picking', string='Transfer',
                                 help='The stock picking transfer being processed.')
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order',
                                    help='The Manufacturing Order being scanned.')
    mode = fields.Selection([
        ('picking', 'Transfer'),
        ('production', 'Manufacturing'),
        ('general', 'General')
    ], default='general', required=True,
        help='Select scanning context: Transfer, Manufacturing, or General lookup.')

    def action_process_scan(self):
        """
        Processes the scanned barcode/QR code based on the selected mode,
        locating the matching product, transfer, manufacturing order, or quality check,
        and directing the user to the correct next step.
        """
        self.ensure_one()
        code = self.scanned_code.strip() if self.scanned_code else ""
        if not code:
            raise UserError(self.env._("Please scan or enter a valid code."))

        if self.mode == 'picking' or (not self.mode and self.picking_id):
            # Purchase or Sale Return Product Scan
            product = self.env['product.product'].search([
                '|',
                ('barcode', '=', code),
                ('default_code', '=', code)
            ], limit=1)
            if not product:
                raise UserError(self.env._("No product found with barcode or reference: %s", code))

            picking = self.picking_id
            check = self.env['quality.check'].search([
                ('picking_id', '=', picking.id),
                ('product_id', '=', product.id),
                ('state', '!=', 'completed')
            ], limit=1)
            if not check:
                check = self.env['quality.check'].search([
                    ('picking_id', '=', picking.id),
                    ('product_id', '=', product.id)
                ], limit=1)

            if not check:
                raise UserError(self.env._("No quality check found for product %s in this "
                                           "transfer.", product.display_name))

            return {
                'name': self.env._('Quality Check'),
                'type': 'ir.actions.act_window',
                'res_model': 'quality.check',
                'view_mode': 'form',
                'res_id': check.id,
                'target': 'current',
            }

        elif self.mode == 'production' or (not self.mode and self.production_id):
            # Manufacturing Order Scan
            mo = self.env['mrp.production'].search([('name', '=', code)], limit=1)
            if not mo:
                raise UserError(self.env._("No Manufacturing Order found with reference: %s", code))

            mo._create_quality_checks()

            check = self.env['quality.check'].search([
                ('production_id', '=', mo.id),
                ('state', '!=', 'completed')
            ], limit=1)
            if not check:
                check = self.env['quality.check'].search([
                    ('production_id', '=', mo.id)
                ], limit=1)

            if not check:
                default_team = self.env['quality.team'].search([], limit=1)
                if not default_team:
                    default_team = self.env['quality.team'].create({'name': 'General Team'})
                check = self.env['quality.check'].create({
                    'product_id': mo.product_id.id,
                    'production_id': mo.id,
                    'team_id': default_team.id,
                    'state': 'draft',
                })

            return {
                'name': self.env._('Quality Check'),
                'type': 'ir.actions.act_window',
                'res_model': 'quality.check',
                'view_mode': 'form',
                'res_id': check.id,
                'target': 'current',
            }

        else:
            # General scan mode
            product = self.env['product.product'].search([
                '|',
                ('barcode', '=', code),
                ('default_code', '=', code)
            ], limit=1)
            if product:
                check = self.env['quality.check'].search([
                    ('product_id', '=', product.id),
                    ('state', '!=', 'completed')
                ], order='id desc', limit=1)
                if check:
                    return {
                        'name': self.env._('Quality Check'),
                        'type': 'ir.actions.act_window',
                        'res_model': 'quality.check',
                        'view_mode': 'form',
                        'res_id': check.id,
                        'target': 'current',
                    }

            mo = self.env['mrp.production'].search([('name', '=', code)], limit=1)
            if mo:
                mo._create_quality_checks()
                check = self.env['quality.check'].search([
                    ('production_id', '=', mo.id),
                    ('state', '!=', 'completed')
                ], limit=1)
                if not check:
                    check = self.env['quality.check'].search([
                        ('production_id', '=', mo.id)
                    ], limit=1)
                if check:
                    return {
                        'name': self.env._('Quality Check'),
                        'type': 'ir.actions.act_window',
                        'res_model': 'quality.check',
                        'view_mode': 'form',
                        'res_id': check.id,
                        'target': 'current',
                    }

            raise UserError(self.env._("No active Quality Check or record found matching scanned code: %s", code))
