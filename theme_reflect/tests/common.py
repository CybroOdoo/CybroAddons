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

from odoo.tests import HttpCase


class ReflectCommon(HttpCase):
    """Shared helpers for the Theme Reflect tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('base.default_website')
        # A theme's views only exist on a website once the theme is applied.
        theme = cls.env.ref('base.module_theme_reflect')
        cls.website.theme_id = theme
        theme.with_context(load_all_views=True)._theme_load(cls.website)
        # Hide existing products so each test controls what is listed.
        cls.env['product.template'].search([]).write({'is_published': False})
        # Never committed: only the server running these tests can serve it.
        cls.probe = cls.env['ir.attachment'].create({
            'name': 'reflect_probe.txt',
            'raw': b'reflect-probe',
            'public': True,
        })

    def setUp(self):
        super().setUp()
        self._server_checked = False
        # Bind the HTTP opener session to the test database on multi-DB servers.
        self.authenticate(None, None)

    def _check_test_server(self):
        """Fail clearly if another Odoo server is answering on the test port."""
        if self._server_checked:
            return
        self._server_checked = True
        response = super().url_open('/web/content/%s' % self.probe.id)
        if response.content != b'reflect-probe':
            self.fail(
                "HTTP requests are not reaching the test server at %s "
                "(got status %s). Stop the other Odoo server using this port, "
                "or run the tests with a free --http-port (e.g. --http-port 0)."
                % (self.base_url(), response.status_code))

    def url_open(self, url, *args, **kwargs):
        self._check_test_server()
        return super().url_open(url, *args, **kwargs)

    def make_jsonrpc_request(self, route, *args, **kwargs):
        self._check_test_server()
        return super().make_jsonrpc_request(route, *args, **kwargs)

    @classmethod
    def _create_product(cls, name, **values):
        return cls.env['product.template'].create({
            'name': name,
            'list_price': 100.0,
            'is_published': True,
            'sale_ok': True,
            **values,
        })