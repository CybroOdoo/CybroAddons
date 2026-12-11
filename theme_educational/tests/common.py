# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import Command
from odoo.tests import tagged

TAGS = ('post_install', '-at_install', 'theme_educational')


def edu_tagged(cls):
    """Run the test class after install, selectable with /theme_educational."""
    return tagged(*TAGS)(cls)


class EducationalData:
    """Mixin creating the records used by the theme tests."""

    @classmethod
    def _create_edu_data(cls):
        env = cls.env
        cls.website = env['website'].search([], limit=1)
        # Views of a theme_* module only exist on a website once the theme is applied.
        theme = env['ir.module.module'].search([('name', '=', 'theme_educational')], limit=1)
        cls.website.theme_id = theme
        theme._theme_load(cls.website)
        cls.category = env['product.public.category'].create({'name': 'Edu Category'})
        cls.product = env['product.template'].create({
            'name': 'Edu Product',
            'list_price': 25.0,
            'is_published': True,
            'public_categ_ids': [Command.set(cls.category.ids)],
        })
        cls.other_product = env['product.template'].create({
            'name': 'Edu Other Product',
            'list_price': 10.0,
            'is_published': True,
        })
        group = env['slide.channel.tag.group'].create({'name': 'Edu Group', 'is_published': True})
        cls.tag = env['slide.channel.tag'].create({'name': 'Edu Tag', 'group_id': group.id})
        cls.other_tag = env['slide.channel.tag'].create({'name': 'Edu Other Tag', 'group_id': group.id})
        cls.channel = env['slide.channel'].create({
            'name': 'Edu Course Tagged',
            'is_published': True,
            'tag_ids': [Command.set(cls.tag.ids)],
        })
        cls.other_channel = env['slide.channel'].create({
            'name': 'Edu Course Untagged',
            'is_published': True,
            'tag_ids': [Command.set(cls.other_tag.ids)],
        })
