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

from odoo import api, models
from odoo.fields import Domain


class ThemeWebsiteMenu(models.Model):
    _inherit = 'theme.website.menu'

    def _convert_to_base_model(self, website, **kwargs):
        new_menu = super()._convert_to_base_model(website, **kwargs)
        if not new_menu.get('page_id') and self.url and '#' not in self.url:
            page = self.env['website.page'].search(
                website.website_domain() & Domain('url', '=', self.url), limit=1
            )
            if page:
                new_menu['page_id'] = page.id
            else:
                new_menu['manual_url'] = self.url
        return new_menu


class WebsiteMenu(models.Model):
    _inherit = 'website.menu'

    @api.model
    def _converza_fix_theme_menus(self):
        """Ensure theme_converza menu copies keep their target page/url."""
        xmlids = (
            'theme_converza.theme_converza_menu_services',
            'theme_converza.theme_converza_menu_result',
            'theme_converza.theme_converza_menu_case_studies',
            'theme_converza.theme_converza_menu_pricing',
            'theme_converza.theme_converza_menu_contactus',
        )
        theme = self.env.ref('base.module_theme_converza', raise_if_not_found=False)
        websites = self.env['website'].search([('theme_id', '=', theme.id)]) if theme else self.env['website']
        for xmlid in xmlids:
            tmpl = self.env.ref(xmlid, raise_if_not_found=False)
            if not tmpl or not tmpl.url:
                continue
            for website in websites:
                if not tmpl.copy_ids.filtered(lambda m: m.website_id == website):
                    existing = self.search([
                        ('website_id', '=', website.id),
                        ('url', '=', tmpl.url),
                    ], limit=1)
                    if not existing:
                        self.create(tmpl._convert_to_base_model(website))
            for menu in tmpl.copy_ids:
                vals = {}
                if menu.sequence != tmpl.sequence:
                    vals['sequence'] = tmpl.sequence
                if menu.name != tmpl.name:
                    vals['name'] = tmpl.name
                if not (menu.page_id or menu.manual_url):
                    domain = menu.website_id.website_domain() & Domain('url', '=', tmpl.url)
                    page = self.env['website.page'].search(domain, limit=1)
                    if page:
                        vals.update({'page_id': page.id, 'manual_url': ''})
                    else:
                        vals['manual_url'] = tmpl.url
                if vals:
                    menu.write(vals)
