# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL-3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL-3) for more details.
#
#############################################################################
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTawkToWebsiteRendering(TransactionCase):

    PROPERTY_KEY = 'website_tawk_to.property_id'
    WIDGET_KEY = 'website_tawk_to.widget_id'

    TEST_PROPERTY_ID = 'prop123'
    TEST_WIDGET_ID = 'widget456'
    SCRIPT_URL = 'embed.tawk.to/prop123/widget456'

    def setUp(self):
        super().setUp()
        self.icp = self.env['ir.config_parameter'].sudo()
        self.icp.set_str(self.PROPERTY_KEY, self.TEST_PROPERTY_ID)
        self.icp.set_str(self.WIDGET_KEY, self.TEST_WIDGET_ID)
        self.website = self.env['website'].search([], limit=1)

    def _render_snippet(self):
        """Render the Tawk.to block in-process, in the test transaction."""
        html = self.env['ir.qweb']._render(
            'website_tawk_to.tawk_to_snippet', {'website': self.website})
        return str(html)

    # ------------------------------------------------------------------
    # View / configuration
    # ------------------------------------------------------------------
    def test_tawk_view_exists(self):
        """Verify that the inherited website layout view is loaded."""
        view = self.env.ref(
            'website_tawk_to.tawk_to_script', raise_if_not_found=False)
        self.assertTrue(view, 'Tawk.to view was not found.')
        self.assertTrue(view.active, 'Tawk.to view is inactive.')
        self.assertEqual(
            view.inherit_id.xml_id, 'website.layout',
            'Tawk.to view must inherit website.layout.')

    def test_tawk_view_calls_snippet(self):
        """Verify that the layout extension calls the Tawk.to block."""
        view = self.env.ref('website_tawk_to.tawk_to_script')
        self.assertIn('website_tawk_to.tawk_to_snippet', view.arch)

    def test_tawk_configuration(self):
        """Verify that the website configuration method returns the IDs."""
        config = self.website.get_tawk_config()
        self.assertEqual(config.get('tawk_property'), self.TEST_PROPERTY_ID)
        self.assertEqual(config.get('tawk_widget'), self.TEST_WIDGET_ID)

    def test_settings_form_persists_tawk_config(self):
        """Verify that saving res.config.settings updates get_tawk_config."""
        form = Form(self.env['res.config.settings'])
        form.property_id = 'form_prop'
        form.widget_id = 'form_widget'
        form.save().execute()

        config = self.website.get_tawk_config()
        self.assertEqual(config.get('tawk_property'), 'form_prop')
        self.assertEqual(config.get('tawk_widget'), 'form_widget')

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def test_script_rendered(self):
        """Verify that the Tawk.to script is rendered."""
        self.assertIn(self.SCRIPT_URL, self._render_snippet())

    def test_script_contains_property_and_widget_ids(self):
        """Verify that both configured IDs appear in the output."""
        html = self._render_snippet()
        self.assertIn(self.TEST_PROPERTY_ID, html)
        self.assertIn(self.TEST_WIDGET_ID, html)

    def test_script_rendered_only_once(self):
        """Verify that the Tawk.to script is rendered only once."""
        self.assertEqual(self._render_snippet().count(self.SCRIPT_URL), 1)

    def test_script_not_rendered_when_unconfigured(self):
        """Verify that the Tawk.to script is omitted when IDs are empty."""
        self.icp.set_str(self.PROPERTY_KEY, False)
        self.icp.set_str(self.WIDGET_KEY, False)
        self.assertNotIn('embed.tawk.to/', self._render_snippet())

    def test_script_not_rendered_when_widget_missing(self):
        """Verify that both IDs are required to render the script."""
        self.icp.set_str(self.WIDGET_KEY, False)
        self.assertNotIn('embed.tawk.to/', self._render_snippet())
