# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies(<https://www.cybrosys.com>)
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
from odoo.tests import HttpCase, tagged

THEME = 'cts_theme_perfume'

# Views (inheriting core templates) the theme must load on the website.
INHERITED_VIEW_KEYS = [
    f'{THEME}.perfume_header',
    f'{THEME}.perfume_contact_us',
    f'{THEME}.footer_default_sample',
    f'{THEME}.perfume_shop_pricelist_selector',
    f'{THEME}.perfume_pricelist_selector_label',
]

# Static snippet templates that must render without any extra values.
SNIPPET_KEYS = [
    f'{THEME}.s_perfume_about',
    f'{THEME}.s_perfume_banner',
    f'{THEME}.s_perfume_images',
    f'{THEME}.s_perfume_show',
    f'{THEME}.s_perfume_video',
    f'{THEME}.s_perfume_shop_method',
    f'{THEME}.cts_new_arrival',
]


@tagged('post_install', '-at_install')
class TestThemePerfume(HttpCase):
    """The theme installs, its views apply on top of Odoo 20 core views and
    the main pages render with the theme markup."""

    def setUp(self):
        super().setUp()
        self.website = self.env.ref('base.default_website')
        self.theme = self.env['ir.module.module'].search(
            [('name', '=', THEME)], limit=1)
        # NOTE: the module name does not start with "theme_", so Odoo loads
        # its templates as plain (global) ir.ui.view records, not as
        # theme.ir.ui.view templates. There is nothing to copy with
        # _theme_load(): the views are active for the website as soon as the
        # module is installed.
        self.View = self.env['ir.ui.view'].with_context(
            website_id=self.website.id)

    # ------------------------------------------------------------------
    # Module / views
    # ------------------------------------------------------------------
    def test_01_theme_installed(self):
        self.assertEqual(self.theme.state, 'installed')
        self.assertIn('website_sale', self.theme.dependencies_id.mapped('name'))

    def test_02_inherited_views_loaded(self):
        """Every inheriting view exists, is active and has its parent view
        (this fails if an xpath no longer matches the core view, since the
        module could not load)."""
        for key in INHERITED_VIEW_KEYS:
            with self.subTest(key=key):
                view = self.env.ref(key, raise_if_not_found=False)
                self.assertTrue(view, f"View {key} was not loaded")
                self.assertEqual(view._name, 'ir.ui.view')
                self.assertTrue(view.active, f"View {key} is not active")
                self.assertTrue(
                    view.inherit_id, f"View {key} has no parent view")

    def test_03_snippets_render(self):
        for key in SNIPPET_KEYS:
            with self.subTest(key=key):
                html = self.View._render_template(key)
                self.assertTrue(str(html).strip(), f"{key} rendered empty")

    def test_04_default_banner_attachment(self):
        """The contact page banner image referenced by the contact view."""
        attachment = self.env.ref(f'{THEME}.perfume_banner_default_image')
        self.assertTrue(attachment.public)
        self.assertEqual(
            attachment.url, f'/{THEME}/static/src/img/Perfume.jpg')

    # ------------------------------------------------------------------
    # Frontend pages
    # ------------------------------------------------------------------
    def test_10_homepage_header_and_footer(self):
        response = self.url_open('/')
        self.assertEqual(response.status_code, 200)
        body = response.text
        self.assertIn('header-right', body, "Theme header not rendered")
        self.assertIn('o_wsale_my_cart', body, "Cart link not rendered")
        self.assertIn('footer-social', body, "Theme footer not rendered")
        # Odoo 20 icons: no Font Awesome class should be left in the footer.
        self.assertNotIn('fa-twitter', body)
        self.assertNotIn('fa-facebook', body)

    def test_11_contactus_page(self):
        response = self.url_open('/contactus')
        self.assertEqual(response.status_code, 200)
        body = response.text
        self.assertIn('s_parallax_is_fixed', body, "Contact banner missing")
        self.assertIn('id="contactus_form"', body, "Contact form missing")
        self.assertIn('Get in Touch', body)

    def test_12_shop_page(self):
        response = self.url_open('/shop')
        self.assertEqual(response.status_code, 200)

    def test_13_shop_pricelist_selector(self):
        """With several selectable pricelists, the selector (with its
        "Pricelist:" label) is shown in the shop top bar."""
        # Pricelists are an opt-in feature in Odoo 20: without this group the
        # website has no pricelists to show (same setup as core's own tests).
        self.env.ref('base.group_user').sudo()._apply_group(
            self.env.ref('product.group_product_pricelist'))
        Pricelist = self.env['product.pricelist']
        for name in ('Perfume Test A', 'Perfume Test B'):
            Pricelist.create({'name': name, 'selectable': True})
        response = self.url_open('/shop')
        self.assertEqual(response.status_code, 200)
        body = response.text
        self.assertIn('name="pricelist_selector"', body)
        self.assertIn('Pricelist:', body)

    def test_14_new_arrivals_route(self):
        self.env['product.template'].create({
            'name': 'Perfume Arrival Test',
            'list_price': 10.0,
            'is_published': True,
        })
        products = self.make_jsonrpc_request(
            '/cts_theme_perfume/new_arrivals', {})
        self.assertIn('Perfume Arrival Test', [p['name'] for p in products])