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

"""Tests for the service charge configuration of the Point of Sale."""
from unittest.mock import patch

from odoo.addons.point_of_sale.tests.common import TestPoSCommon
from odoo.api import Environment
from odoo.exceptions import UserError
from odoo.tests import Form, tagged


@tagged('post_install', '-at_install')
class TestServiceChargesPos(TestPoSCommon):
    """Test the service charge features on pos.config and settings."""

    @classmethod
    def setUpClass(cls):
        """Prepare a POS configuration and a service product."""
        super().setUpClass()
        cls.config = cls.basic_config
        cls.default_product = cls.env.ref(
            'service_charges_pos.product_product_service_charge')
        cls.service_product = cls.env['product.product'].create({
            'name': 'Table Service',
            'type': 'service',
            'sale_ok': True,
        })
        cls.other_company = cls.env['res.company'].create({
            'name': 'Other Company',
        })

    def test_default_values(self):
        """New configurations get the default service charge values."""
        self.assertFalse(self.config.is_service_charges)
        self.assertEqual(self.config.visibility_type, 'global')
        self.assertEqual(self.config.service_charge, 10.0)
        self.assertEqual(self.config.service_charge_type, 'amount')

    def test_default_service_charge_on_module_install(self):
        """The default product is set only on configurations with service
        charges enabled, no open session and a compatible company."""
        self.config.write({'is_service_charges': True,
                           'service_product_id': False})
        self.env['pos.config']._default_service_charge_on_module_install()
        self.assertEqual(self.config.service_product_id,
                         self.default_product)

        self.default_product.company_id = self.other_company
        self.config.service_product_id = self.service_product
        self.env['pos.config']._default_service_charge_on_module_install()
        self.assertFalse(self.config.service_product_id)

    def test_default_service_charge_skips_open_session(self):
        """Configurations with an open session are left untouched."""
        self.config.write({'is_service_charges': True,
                           'service_product_id': self.service_product.id})
        self.open_new_session()
        self.env['pos.config']._default_service_charge_on_module_install()
        self.assertEqual(self.config.service_product_id,
                         self.service_product)

    def test_default_service_charge_without_default_product(self):
        """Without the default product, the service product is cleared."""
        self.config.write({'is_service_charges': True,
                           'service_product_id': self.service_product.id})
        original_ref = Environment.ref

        def ref_without_default(env, xml_id, raise_if_not_found=True):
            """Hide only the default service charge product."""
            if xml_id == 'service_charges_pos.product_product_service_charge':
                return None
            return original_ref(env, xml_id, raise_if_not_found)

        with patch.object(Environment, 'ref', ref_without_default):
            self.env['pos.config']._default_service_charge_on_module_install()
        self.assertFalse(self.config.service_product_id)

    def test_open_ui_without_service_product(self):
        """Opening a session needs a service product when enabled."""
        self.config.write({'is_service_charges': True,
                           'service_product_id': False})
        with self.assertRaises(UserError):
            self.config.open_ui()

    def test_open_ui_with_service_product(self):
        """A session opens when a service product is configured."""
        self.config.write({'is_service_charges': True,
                           'service_product_id': self.service_product.id})
        self.config.open_ui()
        self.assertTrue(self.config.current_session_id)

    def test_special_products(self):
        """Service products are loaded as POS special products."""
        self.config.service_product_id = self.service_product
        self.assertIn(self.service_product,
                      self.config._get_special_products())

    def _settings_form(self):
        """Return a settings form for the test POS configuration."""
        return Form(self.env['res.config.settings'].with_context(
            pos_config_id=self.config.id))

    def test_settings_default_product(self):
        """The settings propose the default product when enabled."""
        self.config.service_product_id = False
        form = self._settings_form()
        form.pos_config_id = self.config
        self.assertFalse(form.pos_service_product_id)
        form.pos_is_service_charges = True
        self.assertEqual(form.pos_service_product_id, self.default_product)

    def test_settings_save_values(self):
        """Saving the settings writes the values on the configuration."""
        form = self._settings_form()
        form.pos_config_id = self.config
        form.pos_is_service_charges = True
        form.pos_service_charge_type = 'percentage'
        form.pos_service_charge = 15.0
        form.pos_service_product_id = self.service_product
        form.pos_visibility_type = 'session'
        form.save().execute()
        self.assertTrue(self.config.is_service_charges)
        self.assertEqual(self.config.visibility_type, 'session')
        self.assertEqual(self.config.service_charge_type, 'percentage')
        self.assertEqual(self.config.service_charge, 15.0)
        self.assertEqual(self.config.service_product_id,
                         self.service_product)

    def test_settings_other_company_product(self):
        """A product of another company is not proposed."""
        self.default_product.company_id = self.other_company
        self.config.service_product_id = False
        form = self._settings_form()
        form.pos_config_id = self.config
        form.pos_is_service_charges = True
        self.assertFalse(form.pos_service_product_id)
