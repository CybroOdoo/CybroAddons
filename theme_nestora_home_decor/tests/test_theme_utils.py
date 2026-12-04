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
from odoo.tests import TransactionCase, tagged

from odoo.addons.theme_nestora_home_decor.models.theme_utils import (
    NESTORA_TILE_CLASSES,
)


@tagged('post_install', '-at_install')
class TestThemeUtils(TransactionCase):
    """Test the defaults the theme sets when it is applied to a website."""

    @classmethod
    def setUpClass(cls):
        """Create a website and the theme utils bound to it."""
        super().setUpClass()
        cls.website = cls.env['website'].create({'name': 'Nestora Test'})
        cls.utils = cls.env['theme.utils'].with_context(
            website_id=cls.website.id)

    def test_post_copy(self):
        """Applying the theme sets the shop defaults and the images."""
        self.utils._theme_nestora_home_decor_post_copy(
            'theme_nestora_home_decor')
        self.assertEqual(self.website.shop_ppr, 3)
        self.assertEqual(
            self.website.shop_opt_products_design_classes,
            NESTORA_TILE_CLASSES)
        self.assertTrue(self.website.logo)
        self.assertTrue(self.website.favicon)

    def test_resolve_placeholders(self):
        """Placeholders of the theme views are replaced on the website."""
        view = self.env['ir.ui.view'].create({
            'name': 'Nestora placeholder test',
            'key': 'theme_nestora_home_decor.placeholder_test',
            'type': 'qweb',
            'website_id': self.website.id,
            'arch_db': '<div>nestora_category_lighting</div>',
        })
        self.utils._nestora_resolve_placeholders(self.website)
        self.assertNotIn('nestora_category_lighting', view.arch_db)

    def test_resolve_placeholders_with_category(self):
        """A family category gives its URL."""
        Category = self.env['product.public.category']
        if not Category.search([('name', '=', 'Furniture')], limit=1):
            Category.create({'name': 'Furniture'})
        category = Category.search([('name', '=', 'Furniture')], limit=1)
        view = self.env['ir.ui.view'].create({
            'name': 'Nestora category test',
            'key': 'theme_nestora_home_decor.category_test',
            'type': 'qweb',
            'website_id': self.website.id,
            'arch_db': '<a href="nestora_category_furniture">x</a>',
        })
        self.utils._nestora_resolve_placeholders(self.website)
        self.assertIn(category.website_url, view.arch_db)

    def test_remove_default_menus(self):
        """Untouched default blog and contact entries are removed."""
        menu = self.env['website.menu'].create({
            'name': 'Contact us',
            'url': '/contactus',
            'website_id': self.website.id,
            'parent_id': self.website.menu_id.id,
        })
        self.utils._nestora_remove_default_menus(self.website)
        self.assertFalse(menu.exists())
