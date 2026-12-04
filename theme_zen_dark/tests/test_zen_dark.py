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
from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestZenDarkConfiguration(TransactionCase):
    def test_theme_configuration(self):
        website = self.env.ref('base.default_website')
        website.shop_opt_products_design_classes = 'o_wsale_products_opt_design_list'
        self.env['theme.utils'].with_context(website_id=website.id)._theme_zen_dark_post_copy(None)
        website = website.with_context(website_id=website.id)
        self.assertTrue(website.viewref('website.template_header_hamburger').active)
        self.assertFalse(website.viewref('website.template_header_default').active)
        self.assertNotIn('o_wsale_products_opt_design_list', website.shop_opt_products_design_classes)
        self.assertIn('o_wsale_products_opt_design_thumbs', website.shop_opt_products_design_classes)


@tagged('post_install', '-at_install')
class TestZenDarkWebsite(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('base.default_website')
        theme = cls.env['ir.module.module'].search([('name', '=', 'theme_zen_dark')])
        cls.website.theme_id = theme
        theme.with_context(website_id=cls.website.id, apply_new_theme=True)._theme_load(cls.website)
        cls.blog = cls.env['blog.blog'].create({'name': 'Dark migration blog', 'website_id': cls.website.id})
        cls.posts = cls.env['blog.post'].create([
            {'name': f'Dark migration story {i}', 'blog_id': cls.blog.id,
             'content': f'<p>Migration story content {i}</p>', 'is_published': True,
             'published_date': fields.Datetime.now() - timedelta(days=i + 1)}
            for i in range(4)
        ])
        cls.env['blog.post'].create({
            'name': 'Hidden scheduled story', 'blog_id': cls.blog.id,
            'publish_on': fields.Datetime.now() + timedelta(days=7), 'is_published': False,
        })
        snippets = ('banner', 'index_about', 'zen_members', 'zen_client', 'zen_recent', 'zen_video')
        view = cls.env['ir.ui.view'].create({
            'name': 'Zen Dark migration test', 'type': 'qweb',
            'key': 'theme_zen_dark.migration_test',
            'arch_db': '<t t-name="theme_zen_dark.migration_test"><t t-call="website.layout">'
                       '<div id="wrap">' +
                       ''.join(f'<t t-call="theme_zen_dark.{name}"/>' for name in snippets) +
                       ('<t t-call="website_blog.dynamic_filter_template_blog_post_horizontal" '
                        'records="[{&quot;_record&quot;: post} for post in env[&quot;blog.post&quot;].search('
                        f'[(&quot;blog_id&quot;,&quot;=&quot;,{cls.blog.id}), '
                        '(&quot;is_published&quot;,&quot;=&quot;,True)], limit=1)]"/>') +
                       '</div></t></t>',
        })
        cls.env['website.page'].create({
            'name': 'Zen Dark migration test', 'url': '/zen-dark-migration-test',
            'view_id': view.id, 'website_id': cls.website.id, 'is_published': True,
        })

    def test_public_pages(self):
        product = self.env['product.template'].create({
            'name': 'Dark migration product', 'sale_ok': True, 'is_published': True,
        })
        for url in ('/', '/about_theme_zen_dark', '/services_theme_zen_dark',
                    '/portfolio_theme_zen_dark', '/contactus', '/shop', '/shop/wishlist',
                    '/blog', self.posts[0].website_url, product.website_url,
                    '/zen-dark-migration-test'):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertTrue(html.fromstring(response.content).xpath('//header'), url)

    def test_recent_posts_and_blog_filters(self):
        response = self.url_open('/blog')
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        recent = page.xpath('//*[contains(concat(" ", @class, " "), " zen_wrapper ")]')
        self.assertEqual(len(recent), 3)
        titles = [' '.join(el.text_content().split()) for el in recent]
        for post, title in zip(self.posts[:3], titles):
            self.assertIn(post.name, title)
        self.assertNotIn('Hidden scheduled story', response.text)
        self.assertEqual(self.url_open('/blog?search=story').status_code, 200)
        self.assertEqual(self.url_open(f'/blog/{self.blog.id}/{self.posts[0].id}').status_code, 200)

    def test_shop_pagination_and_wishlist(self):
        self.website.shop_ppg = 1
        self.env['product.template'].create([
            {'name': f'Dark shop product {i}', 'sale_ok': True, 'is_published': True}
            for i in range(2)
        ])
        page = html.fromstring(self.url_open('/shop').content)
        self.assertTrue(page.xpath('//div[@id="o_wsale_pager"]//*[contains(@class,"pagination1")]'))
        self.assertTrue(page.xpath('//button[contains(@class,"btn-change1")][@data-product-id]'))

    def test_browser_interactions(self):
        self.browser_js(
            '/zen-dark-migration-test',
            """
            (async () => {
                const menu = document.querySelector('#menu-bar');
                const panel = document.querySelector('#top_menu_collapse');
                menu.click();
                for (let i = 0; i < 40 && !panel.classList.contains('show'); i++) {
                    await new Promise(resolve => setTimeout(resolve, 50));
                }
                if (!panel.classList.contains('show') || !menu.classList.contains('change')) {
                    throw new Error('Header menu did not open or animate');
                }
                menu.click();
                const trigger = document.querySelector('.zen-dark-video [data-fancybox]');
                trigger.click();
                const dialog = document.querySelector('.zen-dark-video-dialog');
                if (!dialog.open) throw new Error('Video popup did not open');
                dialog.querySelector('.zen-dark-video-close').click();
                await new Promise(resolve => setTimeout(resolve, 100));
                if (dialog.open || dialog.querySelector('iframe').hasAttribute('src')) {
                    throw new Error('Video did not stop on close');
                }
                const carousel = document.querySelector('[id^="zenDarkBanner"]');
                const oldSlide = carousel.querySelector('.carousel-item.active');
                carousel.querySelector('[data-bs-slide="next"]').click();
                for (let i = 0; i < 50 && oldSlide.classList.contains('active'); i++) {
                    await new Promise(resolve => setTimeout(resolve, 100));
                }
                if (oldSlide.classList.contains('active')) throw new Error('Carousel did not advance');
                console.log('test successful');
            })();
            """,
            ready="document.body.getAttribute('is-ready') === 'true'",
            timeout=60,
        )

    def test_selectable_pricelists(self):
        self.env.ref('base.user_root').write({
            'group_ids': [(4, self.env.ref('product.group_product_pricelist').id)],
        })
        pricelists = self.env['product.pricelist'].create([
            {'name': f'Dark selectable price {i}', 'currency_id': self.website.currency_id.id,
             'website_id': self.website.id, 'selectable': True}
            for i in range(2)
        ])
        response = self.url_open('/shop')
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        for pricelist in pricelists:
            self.assertTrue(page.xpath(f'//a[@href="/shop/change_pricelist/{pricelist.id}"]'))
