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
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPosTemplate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Setup PosPrintTemplate
        cls.template1 = cls.env['pos.print.template'].create({
            'name': 'Template 1',
            'is_default': True
        })
        cls.template2 = cls.env['pos.print.template'].create({
            'name': 'Template 2',
            'is_default': False
        })
        cls.report = cls.env.ref(
            "direct_print_pos.action_report_pos_receipt_direct_print",
            raise_if_not_found=False,
        )

    def test_pos_template_check_one_default(self):
        """Test the _check_one_default constraint method in pos.print.template."""
        self.assertTrue(self.template1.is_default)
        self.assertFalse(self.template2.is_default)

        # When setting template2 as default, template1 should be unchecked
        self.template2.is_default = True
        self.template1.invalidate_recordset(['is_default'])

        self.assertTrue(self.template2.is_default)
        self.assertFalse(self.template1.is_default)

        # Creating a new default template should uncheck existing ones
        template3 = self.env['pos.print.template'].create({
            'name': 'Template 3',
            'is_default': True
        })
        self.template2.invalidate_recordset(['is_default'])
        self.assertTrue(template3.is_default)
        self.assertFalse(self.template2.is_default)

        # Setting is_default to False should not affect other records
        template3.is_default = False
        self.assertFalse(template3.is_default)

    def test_pos_template_default_values(self):
        """Test default field values when creating a pos.print.template."""
        template = self.env['pos.print.template'].create({
            'name': 'New Template',
        })
        self.assertTrue(template.active, "active should default to True")
        self.assertFalse(template.is_default, "is_default should default to False")
        self.assertFalse(template.report_id, "report_id should be unset by default")

    def test_pos_template_report_relation(self):
        """Test assigning, updating, and clearing the report_id relation."""
        self.assertTrue(self.report, "Default direct print POS report action must exist")
        template = self.env['pos.print.template'].create({
            'name': 'Template with Report',
            'report_id': self.report.id,
        })
        self.assertEqual(template.report_id, self.report)
        self.assertEqual(template.report_id.model, 'pos.order')

        alt_report = self.env['ir.actions.report'].create({
            'name': 'Custom POS Receipt Test',
            'model': 'pos.order',
            'report_type': 'qweb-pdf',
            'report_name': 'direct_print_pos.pos_receipt_template_alt',
        })
        template.report_id = alt_report
        self.assertEqual(template.report_id, alt_report)

        template.report_id = False
        self.assertFalse(template.report_id)

    def test_pos_template_check_one_default_batch_and_idempotent(self):
        """Test _check_one_default handles re-saving same default and batch create with one default."""
        # Re-writing is_default=True on the current default keeps it True
        self.template1.write({'is_default': True})
        self.assertTrue(self.template1.is_default)

        # Batch creating records where one is default leaves only that default active
        created = self.env['pos.print.template'].create([
            {'name': 'Batch Non-Default', 'is_default': False},
            {'name': 'Batch Default', 'is_default': True},
        ])
        defaults = self.env['pos.print.template'].search([('is_default', '=', True)])
        self.assertEqual(defaults, created[1])

    def test_pos_template_access_rights(self):
        """Test POS Manager, POS User, and plain internal user ACLs on pos.print.template."""
        pos_manager = self.env['res.users'].create({
            'name': 'POS Manager',
            'login': 'pos_manager_tpl_test',
            'email': 'pos_manager_tpl@test.com',
            'groups_id': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('point_of_sale.group_pos_manager').id,
            ])],
        })
        pos_user = self.env['res.users'].create({
            'name': 'POS User',
            'login': 'pos_user_tpl_test',
            'email': 'pos_user_tpl@test.com',
            'groups_id': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('point_of_sale.group_pos_user').id,
            ])],
        })
        plain_user = self.env['res.users'].create({
            'name': 'Plain User',
            'login': 'plain_user_tpl_test',
            'email': 'plain_user_tpl@test.com',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id])],
        })

        # POS Manager has full CRUD access
        mgr_template = self.env['pos.print.template'].with_user(pos_manager).create({
            'name': 'Manager Created Template',
        })
        self.assertEqual(mgr_template.with_user(pos_manager).name, 'Manager Created Template')
        mgr_template.with_user(pos_manager).write({'name': 'Manager Updated Template'})
        self.assertEqual(mgr_template.name, 'Manager Updated Template')

        # POS User can read, but cannot create, write, or unlink
        read_rec = self.env['pos.print.template'].with_user(pos_user).browse(mgr_template.id)
        self.assertEqual(read_rec.name, 'Manager Updated Template')
        with self.assertRaises(AccessError):
            self.env['pos.print.template'].with_user(pos_user).create({'name': 'Forbidden'})
        with self.assertRaises(AccessError):
            read_rec.write({'name': 'Forbidden'})
        with self.assertRaises(AccessError):
            read_rec.unlink()

        # Plain internal user without POS access cannot read
        with self.assertRaises(AccessError):
            self.env['pos.print.template'].with_user(plain_user).search([])

        # POS Manager can unlink
        mgr_template.with_user(pos_manager).unlink()
        self.assertFalse(mgr_template.exists())

    def test_pos_template_archiving(self):
        """Test archiving a pos.print.template record."""
        template = self.env['pos.print.template'].create({
            'name': 'Archived Template',
            'active': False,
        })
        active_templates = self.env['pos.print.template'].search([('id', '=', template.id)])
        self.assertFalse(active_templates, "Archived template should not be returned by standard search")

        all_templates = self.env['pos.print.template'].with_context(active_test=False).search([('id', '=', template.id)])
        self.assertTrue(all_templates, "Archived template should be found with active_test=False")
