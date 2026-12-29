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
from . import models
from . import controllers


def post_init_hook(env):
    """Apply CineVerse to the current website after installation."""
    website = env['website'].browse(env.context.get('website_id')).exists()
    if not website:
        website = env['website'].search([], limit=1)
    theme = env['ir.module.module'].search(
        [('name', '=', 'theme_cineverse')], limit=1
    )
    if website and theme:
        website.theme_id = theme.id


def uninstall_hook(env):
    """Remove menus created from CineVerse theme menu templates."""
    theme_menu_data = env['ir.model.data'].search([
        ('module', '=', 'theme_cineverse'),
        ('model', '=', 'theme.website.menu'),
    ])
    if theme_menu_data:
        menus = env['website.menu'].search([
            ('theme_template_id', 'in', theme_menu_data.mapped('res_id'))
        ])
        menus.unlink()
