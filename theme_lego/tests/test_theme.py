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

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestThemeLego(TransactionCase):

    def test_deal_check_defaults_to_false(self):
        product = self.env['product.template'].create({'name': 'Lego Default Product'})
        self.assertFalse(product.deal_check)

    def test_deal_check_is_in_product_form(self):
        view = self.env.ref('product.product_template_only_form_view')
        arch = self.env['product.template'].get_view(view.id, 'form')['arch']
        self.assertIn('deal_check', arch)

    def test_theme_apply_sets_views(self):
        """ post_copy: Lego header on, price filter on, header pricelist selector off. """
        module = self.env['ir.module.module'].search([('name', '=', 'theme_lego')], limit=1)
        self.assertTrue(module, "theme_lego module not found")
        website = self.env.ref('base.default_website')
        module._theme_load(website)
        self.env['theme.utils'].with_context(website_id=website.id)._theme_lego_post_copy(module)

        def _view(key):
            views = self.env['ir.ui.view'].with_context(active_test=False).search([
                ('key', '=', key),
                ('website_id', 'in', [False, website.id]),
            ])
            # the website-specific copy wins over the generic view
            return views.sorted(lambda v: bool(v.website_id))[-1:]

        self.assertTrue(_view('theme_lego.template_header_default_inherited').active)
        self.assertTrue(_view('website_sale.filter_products_price').active)
        self.assertFalse(_view('website_sale.header_pricelist_selector').active)