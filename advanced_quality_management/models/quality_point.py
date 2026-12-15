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


class QualityPoint(models.Model):
    _name = 'quality.point'
    _description = 'Quality Control Point'
    _order = 'name desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New',
                       help='Unique reference sequence for the quality control point.')
    title = fields.Char(required=True, help='Short description of the quality checkpoint.')
    product_categ_ids = fields.Many2many('product.category', 'aqm_quality_point_categ_rel',
                                         'point_id', 'categ_id', string='Product Categories',
                                         help='Product categories to inspect.')
    picking_type_id = fields.Many2one('stock.picking.type', string='Operation Type', required=True,
                                      help='Operation stage where inspection occurs.')

    validation_type = fields.Selection([
        ('pass_fail', 'Pass / Fail'),
        ('measurement', 'Measurement'),
        ('notes', 'Notes')
    ], required=True, default='pass_fail',
        help='Determines the validation criteria: Pass/Fail, Measurement, or descriptive Notes.')

    norm = fields.Float(string='Target Measure',
                        help='The target value or expected standard for measurement validation.')
    tolerance_min = fields.Float(string='Min Tolerance',
                                 help='The minimum acceptable value for measurement validation.')
    tolerance_max = fields.Float(string='Max Tolerance',
                                 help='The maximum acceptable value for measurement validation.')
    norm_unit = fields.Char(string='Unit of Measure', help='Example: mm, kg, V')

    instructions = fields.Html(help='Detailed steps to guide the inspector.')
    team_id = fields.Many2one('quality.team', string='Quality Team', required=True,
                              help='Team responsible for performing the check.')
    user_id = fields.Many2one(
        'res.users', string='Responsible User',
        help='User responsible for executing the check.'
    )
    active = fields.Boolean(default=True, help='Only active quality points will trigger checks.')
    inspection_cost = fields.Float(
        default=0.0,
        help='Standard overhead/setup cost associated with inspecting a unit at this checkpoint.'
    )
    labor_cost = fields.Float(default=0.0,
                              help='Estimated labor cost required to execute one check at this checkpoint.')
    test_cost = fields.Float(default=0.0,
                             help='Consumables or external testing cost incurred per inspection.')
    check_ids = fields.One2many('quality.check', 'point_id', string='Quality Checks',
                                help='History of all quality checks triggered from this checkpoint.')

    @api.model_create_multi
    def create(self, vals_list):
        """
        Creates new quality.point records, automatically generating a sequence code
        for the name of the quality checkpoint.
        """
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('quality.point.seq') or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_has_checks(self):
        """
        Prevent deleting a quality point that already generated quality checks
        (the database foreign key would otherwise fail with a raw SQL error).
        Archive the point instead.
        """
        if self.env['quality.check'].search_count([('point_id', 'in', self.ids)], limit=1):
            raise UserError(self.env._(
                "You cannot delete a quality point that already has quality checks. Archive it instead."))
