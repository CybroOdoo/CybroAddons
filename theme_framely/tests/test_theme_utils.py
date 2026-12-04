# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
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
################################################################################
from odoo.tests import TransactionCase, tagged

from odoo.addons.theme_framely.models.theme_utils import FRAMELY_TILE_CLASSES


@tagged('post_install', '-at_install')
class TestThemeUtils(TransactionCase):
    """Test Framely product fields and theme post-copy configuration."""

    @classmethod
    def setUpClass(cls):
        """Create an isolated website and bound theme.utils recordset."""
        super().setUpClass()
        cls.website = cls.env['website'].create({'name': 'Framely Test'})
        cls.utils = cls.env['theme.utils'].with_context(
            website_id=cls.website.id)

    def test_post_copy_defaults(self):
        """Applying the theme sets shop, wishlist, and logo defaults."""
        self.utils._theme_framely_post_copy('theme_framely')
        self.assertEqual(self.website.shop_ppr, 4)
        self.assertEqual(self.website.shop_gap, '24px')
        self.assertTrue(self.website.show_category_title)
        self.assertEqual(
            self.website.shop_opt_products_design_classes,
            FRAMELY_TILE_CLASSES)
        self.assertEqual(
            self.website.wishlist_opt_products_design_classes,
            FRAMELY_TILE_CLASSES)
        self.assertEqual(self.website.wishlist_grid_columns, 4)
        self.assertEqual(self.website.wishlist_gap, '24px')
        self.assertTrue(self.website.logo)

    def test_resolve_placeholders(self):
        """Filter and mailing-list placeholders are resolved on website views."""
        view = self.env['ir.ui.view'].create({
            'name': 'Framely placeholder test',
            'key': 'theme_framely.placeholder_test',
            'type': 'qweb',
            'website_id': self.website.id,
            'arch_db': (
                '<div data-filter-id="framely_filter_all" '
                'data-list-id="framely_mailing_list"/>'
            ),
        })
        self.utils._framely_resolve_placeholders(self.website)
        self.assertNotIn('framely_filter_all', view.arch_db)
        self.assertNotIn('framely_mailing_list', view.arch_db)

    def test_remove_default_menus(self):
        """Untouched default menus are removed while custom menus stay."""
        default_menu = self.env['website.menu'].create({
            'name': 'Contact us',
            'url': '/contactus',
            'website_id': self.website.id,
            'parent_id': self.website.menu_id.id,
        })
        custom_menu = self.env['website.menu'].create({
            'name': 'Custom',
            'url': '/custom-page',
            'website_id': self.website.id,
            'parent_id': self.website.menu_id.id,
        })
        self.utils._framely_remove_default_menus(self.website)
        self.assertFalse(default_menu.exists())
        self.assertTrue(custom_menu.exists())

    def test_product_brand_name(self):
        """Products store the optional eyewear brand name."""
        product = self.env['product.template'].create({
            'name': 'Ashcroft Frame',
            'brand_name': 'Framely Atelier',
        })
        self.assertEqual(product.brand_name, 'Framely Atelier')

