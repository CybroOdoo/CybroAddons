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

import json

from odoo.tests import HttpCase


class LegoHttpCase(HttpCase):
    """ Base class with a helper to call the theme's JSON-RPC routes. """

    def _rpc(self, route, params=None):
        """ Call a `type='jsonrpc'` route as a public visitor and return the result. """
        response = self.url_open(
            route,
            data=json.dumps({
                'jsonrpc': '2.0',
                'method': 'call',
                'params': params or {},
                'id': 1,
            }),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200, f"{route} returned {response.status_code}")
        payload = response.json()
        self.assertNotIn('error', payload, payload.get('error'))
        return payload['result']

    def _apply_theme(self):
        """ Apply theme_lego on the current website (runs `_theme_lego_post_copy`). """
        module = self.env['ir.module.module'].search([('name', '=', 'theme_lego')], limit=1)
        self.assertTrue(module, "theme_lego module not found")
        website = self.env.ref('base.default_website')
        module._theme_load(website)
        return website
