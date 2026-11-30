# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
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
from unittest.mock import patch
import odoo
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestResConfigSettings(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env.ref("direct_print_pos.group_pos_template_enabled")
        cls.test_user = cls.env['res.users'].create({
            'name': 'Test User',
            'login': 'testuser_%s' % cls.__name__,
            'email': 'test@test.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                cls.env.ref('base.group_system').id
            ])]
        })
        cls.report = cls.env.ref(
            "direct_print_pos.action_report_pos_receipt_direct_print",
            raise_if_not_found=False,
        )

    def test_set_values_enable_pos_templates(self):
        """Test set_values when enable_pos_templates is True:
        - Config parameter direct_print_pos.enable_pos_templates is stored
        - Current user is added to group_pos_template_enabled
        - Default template is automatically created if none exists
        """
        # Ensure no default template exists initially
        self.env['pos.print.template'].search([('is_default', '=', True)]).unlink()

        config = self.env['res.config.settings'].with_user(self.test_user).create({
            'enable_pos_templates': True,
        })
        config.set_values()

        param_val = self.env['ir.config_parameter'].sudo().get_param(
            'direct_print_pos.enable_pos_templates'
        )
        self.assertEqual(param_val, 'True')
        reloaded = self.env['res.config.settings'].with_user(self.test_user).create({})
        self.assertTrue(reloaded.enable_pos_templates)

        self.group.invalidate_recordset(['users'])
        self.assertIn(self.test_user, self.group.users, "User should be added to template enabled group")

        default_template = self.env['pos.print.template'].search([('is_default', '=', True)])
        self.assertTrue(default_template, "Default template should be created when templates enabled")
        self.assertEqual(default_template.name, "Default POS Receipt")
        if self.report:
            self.assertEqual(default_template.report_id, self.report)

    def test_set_values_enable_preserves_existing_default_template(self):
        """Test set_values with enable_pos_templates=True does not overwrite an existing default template."""
        self.env['pos.print.template'].search([('is_default', '=', True)]).unlink()
        custom_default = self.env['pos.print.template'].create({
            'name': 'Custom Default',
            'is_default': True,
        })

        config = self.env['res.config.settings'].with_user(self.test_user).create({
            'enable_pos_templates': True,
        })
        config.set_values()

        defaults = self.env['pos.print.template'].search([('is_default', '=', True)])
        self.assertEqual(defaults, custom_default)

    def test_set_values_disable_pos_templates(self):
        """Test set_values when enable_pos_templates is False:
        - Config parameter is cleared
        - All users are removed from group_pos_template_enabled
        """
        other_user = self.env['res.users'].create({
            'name': 'Other User',
            'login': 'otheruser_%s' % self.__class__.__name__,
            'email': 'other@test.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        # Add multiple users to group first
        self.group.sudo().write({'users': [(4, self.test_user.id), (4, other_user.id)]})
        self.group.invalidate_recordset(['users'])
        self.assertIn(self.test_user, self.group.users)
        self.assertIn(other_user, self.group.users)

        config = self.env['res.config.settings'].with_user(self.test_user).create({
            'enable_pos_templates': False,
        })
        config.set_values()

        param_val = self.env['ir.config_parameter'].sudo().get_param(
            'direct_print_pos.enable_pos_templates'
        )
        self.assertFalse(param_val)
        reloaded = self.env['res.config.settings'].with_user(self.test_user).create({})
        self.assertFalse(reloaded.enable_pos_templates)

        self.group.invalidate_recordset(['users'])
        self.assertFalse(self.group.users, "All users should be removed from group when templates disabled")

    def test_create_default_pos_template_success(self):
        """Test _create_default_pos_template creates a default template when none exists."""
        self.env['pos.print.template'].search([('is_default', '=', True)]).unlink()

        config = self.env['res.config.settings'].create({})
        config._create_default_pos_template()

        default_templates = self.env['pos.print.template'].search([('is_default', '=', True)])
        self.assertEqual(len(default_templates), 1, "Exactly one default template should be created")
        self.assertEqual(default_templates.name, "Default POS Receipt")
        self.assertTrue(default_templates.is_default)
        if self.report:
            self.assertEqual(default_templates.report_id, self.report)

    def test_create_default_pos_template_already_exists(self):
        """Test _create_default_pos_template returns early when a default template already exists."""
        if not self.env['pos.print.template'].search_count([('is_default', '=', True)]):
            self.env['pos.print.template'].create({
                'name': 'Existing Default',
                'is_default': True
            })
        initial_count = self.env['pos.print.template'].search_count([('is_default', '=', True)])

        config = self.env['res.config.settings'].create({})
        config._create_default_pos_template()

        new_count = self.env['pos.print.template'].search_count([('is_default', '=', True)])
        self.assertEqual(initial_count, new_count, "No new template should be created if one already exists.")

    def test_create_default_pos_template_missing_report(self):
        """Test _create_default_pos_template returns early when the report is missing."""
        self.env['pos.print.template'].search([('is_default', '=', True)]).unlink()

        config = self.env['res.config.settings'].create({})

        orig_ref = odoo.api.Environment.ref

        def mock_ref(env_self, xml_id, raise_if_not_found=True):
            if xml_id == 'direct_print_pos.action_report_pos_receipt_direct_print':
                return False
            return orig_ref(env_self, xml_id, raise_if_not_found=raise_if_not_found)

        with patch.object(odoo.api.Environment, 'ref', autospec=True, side_effect=mock_ref):
            config._create_default_pos_template()
            default_template = self.env['pos.print.template'].search([('is_default', '=', True)])
            self.assertFalse(default_template, "Template should not be created if report is not found.")


