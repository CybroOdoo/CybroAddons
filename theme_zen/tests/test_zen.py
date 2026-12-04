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

from lxml import html

from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestZenConfiguration(TransactionCase):
    def test_header_configuration(self):
        website = self.env.ref('base.default_website')
        self.env['theme.utils'].with_context(website_id=website.id)._theme_zen_post_copy(None)
        website = website.with_context(website_id=website.id)
        self.assertTrue(website.viewref('website.template_header_hamburger').active)
        self.assertFalse(website.viewref('website.template_header_default').active)
        self.assertTrue(website.viewref('website.header_visibility_disappears').active)


@tagged('post_install', '-at_install')
class TestZenWebsite(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        website = cls.env.ref('base.default_website')
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_zen')])
        website.theme_id = theme
        theme.with_context(website_id=website.id, apply_new_theme=True)._theme_load(website)
        snippets = ('banner', 'index_about', 'zen_members', 'zen_blog', 'zen_client',
                    'zen_recent', 'zen_video')
        view = cls.env['ir.ui.view'].create({
            'name': 'Zen migration test page', 'type': 'qweb',
            'key': 'theme_zen.migration_test_page',
            'arch_db': '<t t-name="theme_zen.migration_test_page"><t t-call="website.layout">'
                       '<div id="wrap">' +
                       ''.join(f'<t t-call="theme_zen.{name}"/>' for name in snippets) +
                       '</div></t></t>',
        })
        cls.env['website.page'].create({
            'name': 'Zen migration test', 'url': '/zen-migration-test',
            'view_id': view.id, 'website_id': website.id, 'is_published': True,
        })

    def test_public_pages(self):
        for url in ('/', '/about_theme_zen', '/services_theme_zen',
                    '/portfolio_theme_zen', '/blog_theme_zen', '/shop', '/shop/wishlist', '/contactus',
                    '/zen-migration-test'):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200, url)
            page = html.fromstring(response.content)
            self.assertTrue(page.xpath('//a[@href="/portfolio_theme_zen"]'), url)
            self.assertFalse(page.xpath('//*[contains(concat(" ", @class, " "), " fa ")]'), url)

    def test_shop_pagination(self):
        self.env.ref('base.default_website').shop_ppg = 1
        self.env['product.template'].create([
            {'name': f'Zen migration product {i}', 'is_published': True, 'sale_ok': True}
            for i in range(2)
        ])
        page = html.fromstring(self.url_open('/shop?ppg=1').content)
        self.assertTrue(page.xpath('//div[@id="o_wsale_pager"]//div[@class="pagination1"]'))
        self.assertTrue(page.xpath('//div[@class="pagination1"]//a[contains(@href,"/shop/page/2")]'))

    def test_carousels_and_video(self):
        self.browser_js(
            '/zen-migration-test',
            """
            (async () => {
                const trigger = document.querySelector('.zen-video [data-fancybox]');
                trigger.click();
                const dialog = document.querySelector('.zen-video-dialog');
                if (!dialog.open) throw new Error('Video dialog did not open');
                if (!dialog.querySelector('iframe').src.includes('/embed/AC1cREPIw_o')) {
                    throw new Error('Incorrect video URL');
                }
                dialog.querySelector('.zen-video-close').click();
                await new Promise(resolve => setTimeout(resolve, 100));
                if (dialog.open || dialog.querySelector('iframe').hasAttribute('src')) {
                    throw new Error('Video did not stop on close');
                }
                const carousel = document.querySelector('[id^="zenBanner"]');
                const oldActive = carousel.querySelector('.carousel-item.active');
                carousel.querySelector('[data-bs-slide="next"]').click();
                for (let i = 0; i < 50 && oldActive.classList.contains('active'); i++) {
                    await new Promise(resolve => setTimeout(resolve, 100));
                }
                if (oldActive.classList.contains('active')) throw new Error('Carousel did not advance');
                console.info('test successful');
            })();
            """,
            ready="document.body.getAttribute('is-ready') === 'true'",
            timeout=60,
        )

    def _check_hamburger_header_layout(self):
        self.browser_js(
            '/zen-migration-test',
            """
            (async () => {
                const nav = document.querySelector('header .zen-navbar');
                const toggle = nav.querySelector('.zen-menu-toggle');
                const panel = nav.querySelector('#top_menu_collapse');
                const brand = nav.querySelector('.navbar-brand');
                if (getComputedStyle(panel).display !== 'none') throw new Error('Menu visible before opening');
                if (toggle.getBoundingClientRect().left <= brand.getBoundingClientRect().right) {
                    throw new Error('Hamburger is not aligned to the right of the brand');
                }
                toggle.click();
                for (let i = 0; i < 40 && !panel.classList.contains('show'); i++) {
                    await new Promise(resolve => setTimeout(resolve, 50));
                }
                if (getComputedStyle(panel).display === 'none') throw new Error('Menu did not open');
                for (const [href, icon, text] of [
                    ['/shop/cart', 'shopping_cart', 'My Cart'],
                    ['/shop/wishlist', 'favorite', 'Wishlist'],
                ]) {
                    const link = panel.querySelector(`a[href="${href}"]`);
                    if (!link?.querySelector(`i[data-icon="${icon}"]`) || !link.textContent.includes(text)) {
                        throw new Error(`Missing icon or label for ${href}`);
                    }
                }
                if (panel.getBoundingClientRect().top < toggle.getBoundingClientRect().bottom) {
                    throw new Error('Menu overlaps the header controls');
                }
                toggle.click();
                for (let i = 0; i < 40 && getComputedStyle(panel).display !== 'none'; i++) {
                    await new Promise(resolve => setTimeout(resolve, 50));
                }
                if (getComputedStyle(panel).display !== 'none') throw new Error('Menu did not close');
                console.info('test successful');
            })();
            """,
            ready="document.body.getAttribute('is-ready') === 'true'",
        )

    def test_hamburger_header_layout(self):
        self._check_hamburger_header_layout()

    def test_mobile_header_layout(self):
        self.browser_size = '390x844'
        self._check_hamburger_header_layout()

    def test_search_and_account_layout(self):
        self.browser_js(
            '/zen-migration-test',
            """
            (async () => {
                const panel = document.querySelector('#top_menu_collapse');
                document.querySelector('.zen-menu-toggle').click();
                for (let i = 0; i < 40 && !panel.classList.contains('show'); i++) {
                    await new Promise(resolve => setTimeout(resolve, 50));
                }
                const search = panel.querySelector('.zen-header-search');
                if (search.getBoundingClientRect().width > 321) throw new Error('Search is too wide');
                const name = panel.querySelector('.zen-user-name');
                if (!name?.textContent.trim()) throw new Error('Missing account name');
                panel.querySelector('.zen-user-toggle').click();
                await new Promise(resolve => setTimeout(resolve, 150));
                const menu = panel.querySelector('.zen-account-dropdown');
                if (!menu.classList.contains('show')) throw new Error('Account menu did not open');
                if (getComputedStyle(menu).position !== 'static') throw new Error('Account menu escapes header');
                const account = menu.querySelector('a[href="/my/home"]');
                if (!account) throw new Error('Missing account link');
                if (getComputedStyle(account).color !== 'rgb(255, 255, 255)') {
                    throw new Error('Account text has insufficient contrast');
                }
                if (getComputedStyle(account.querySelector('.oi')).color !== 'rgb(255, 255, 255)') {
                    throw new Error('Account icon has insufficient contrast');
                }
                if (!menu.querySelector('a[href*="logout"], button')) throw new Error('Missing logout action');
                console.info('test successful');
            })();
            """,
            login='admin',
            ready="document.body.getAttribute('is-ready') === 'true'",
        )

    def test_read_more_destinations(self):
        for url in ('/portfolio_theme_zen', '/zen-migration-test'):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200)
            page = html.fromstring(response.content)
            links = page.xpath('//a[contains(concat(" ", @class, " "), " btn-recent ")]/@href')
            self.assertTrue(links, url)
            self.assertEqual(set(links), {'/blog_theme_zen'}, url)
        response = self.url_open('/blog_theme_zen')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(html.fromstring(response.content).xpath('//*[contains(@class,"main_body_blog")]'))

    def test_mobile_account_contrast(self):
        self.browser_size = '390x844'
        self.test_search_and_account_layout()
