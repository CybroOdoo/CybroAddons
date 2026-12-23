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
"""Backend-managed academic program categories and programs."""
import re
from odoo import api, fields, models ,_
from odoo.exceptions import ValidationError


class UniversityProgramCategory(models.Model):
    """Category used to group programs on the public university website."""
    _name = 'university.program.category'
    _description = 'University Program Category'
    _order = 'sequence, name, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    description = fields.Char(translate=True)
    color_bg = fields.Char(string='Background Color', default='#e8f0fe', required=True)
    color_text = fields.Char(string='Text Color', default='#1a3a6b', required=True)
    active = fields.Boolean(default=True)
    website_published = fields.Boolean(string='Published on Website', default=True)
    program_ids = fields.One2many('university.program', 'category_id', string='Programs')
    program_count = fields.Integer(compute='_compute_program_count')

    @api.depends('program_ids')
    def _compute_program_count(self):
        for category in self:
            category.program_count = len(category.program_ids)

    @api.constrains('color_bg', 'color_text')
    def _check_colors(self):
        for category in self:
            for color in (category.color_bg, category.color_text):
                if color and not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                    raise ValidationError(_('Colors must use the six-digit hexadecimal format, e.g. #1a3a6b.'))


class UniversityProgram(models.Model):
    """A degree or academic program displayed in the programs website snippet."""
    _name = 'university.program'
    _description = 'University Program'
    _order = 'sequence, name, id'

    name = fields.Char(required=True, translate=True)
    category_id = fields.Many2one(
        'university.program.category', string='Program Category', required=True,
        ondelete='restrict', index=True,
    )
    description = fields.Text(translate=True)
    icon_class = fields.Char(string='Bootstrap Icon Class', default='bi bi-mortarboard-fill')
    duration = fields.Char(help='For example: 4 Years')
    seats = fields.Char(help='For example: 120 Seats')
    badge = fields.Char(help='Optional highlight displayed on the program card.')
    color_bg = fields.Char(string='Icon Background', default='#e8f0fe', required=True)
    color_text = fields.Char(string='Icon and Link Color', default='#1a3a6b', required=True)
    tag_color_bg = fields.Char(string='Tag Background', default='#e6f4ea', required=True)
    tag_color_text = fields.Char(string='Tag Text Color', default='#1a7a4a', required=True)
    button_text = fields.Char(string='Button Label', default='Learn More', translate=True)
    button_url = fields.Char(string='Button URL', default='/contact')
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    website_published = fields.Boolean(string='Published on Website', default=True)

    @api.constrains('button_url')
    def _check_button_url(self):
        for program in self:
            url = (program.button_url or '').strip()
            if url and not url.startswith(('/', 'https://', 'http://')):
                raise ValidationError(_('The program button URL must be a relative website path or an HTTP(S) URL.'))

    @api.constrains('color_bg', 'color_text', 'tag_color_bg', 'tag_color_text')
    def _check_colors(self):
        for program in self:
            for color in (program.color_bg, program.color_text,
                          program.tag_color_bg, program.tag_color_text):
                if color and not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
                    raise ValidationError(_('Colors must use the six-digit hexadecimal format, e.g. #1a3a6b.'))
