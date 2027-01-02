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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import new_test_user

from .common import AccessStudioCase


@tagged('post_install', '-at_install')
class TestScreenRules(AccessStudioCase):

    def setUp(self):
        super().setUp()
        Menu = self.env['ir.ui.menu']
        action = self.env['ir.actions.act_window'].create({
            'name': 'Probe contacts', 'res_model': 'res.partner', 'view_mode': 'list,form'})
        self.app = Menu.create({'name': 'Probe app'})
        self.folder = Menu.create({'name': 'Probe folder', 'parent_id': self.app.id})
        self.menu = Menu.create({
            'name': 'Probe menu', 'parent_id': self.folder.id, 'action': f'ir.actions.act_window,{action.id}'})
        self.twin = new_test_user(
            self.env, login='access_studio_twin',
            groups='base.group_user,base.group_partner_manager,base.group_allow_export')
        self.form = self.env['ir.ui.view'].create({
            'name': 'probe form', 'model': 'res.partner', 'priority': 1, 'type': 'form', 'arch': """
            <form>
                <header><button name="copy" type="object" string="Probe button"/></header>
                <label for="ref"/><field name="ref" required="name"/>
                <field name="function" invisible="not ref"/>
                <notebook>
                    <page string="Probe tab"><field name="comment"/></page>
                    <page string="Named tab" name="named"><field name="city"/>
                        <field name="child_ids"><list><button name="copy" type="object" string="Line"/>
                            <field name="name"/><field name="ref"/></list></field></page>
                </notebook>
                <chatter/>
            </form>"""})
        self.search = self.env['ir.ui.view'].create({
            'name': 'probe search', 'model': 'res.partner', 'priority': 1, 'type': 'search', 'arch': """
            <search>
                <field name="name"/><field name="ref"/>
                <filter name="with_ref" string="With ref" domain="[('ref', '!=', False)]"/>
                <filter name="people" string="People" domain="[('is_company', '=', False)]"/>
                <filter name="group_city" string="City" context="{'group_by': 'city'}"/>
            </search>"""})

    def menus(self, user=None):
        return self.env['ir.ui.menu'].with_user(user or self.user).load_menus(False)

    def view(self, view_type='form', user=None, **options):
        result = self.env['res.partner'].with_user(user or self.user).get_views(
            [(False, view_type)], {'toolbar': True, **options})
        return etree.fromstring(result['views'][view_type]['arch']), result

    def test_hidden_menu(self):
        self.assertIn(self.menu.id, self.menus())
        self.profile(hidden_menu_ids=[Command.set(self.menu.ids)])
        menus = self.menus()
        for menu in (self.menu, self.folder, self.app):
            self.assertNotIn(menu.id, menus, "folders left empty disappear too")
        self.assertNotIn(self.app.id, menus['root']['children'])
        self.assertIn(self.menu.id, self.menus(self.twin))

    def test_menu_cache_is_not_shared(self):
        """Users with the same groups share Odoo's menu cache, not their profiles."""
        self.profile(model_rule_ids=self.model_rule(no_read=True))
        Menu = self.env['ir.ui.menu']
        self.assertNotIn(self.menu.id, self.menus())
        self.assertIn(self.menu.id, self.menus(self.twin))
        self.env.transaction.invalidate_ormcache()
        self.assertIn(self.menu.id, self.menus(self.twin))
        self.assertNotIn(self.menu.id, self.menus())
        self.assertNotIn(self.app.id, Menu.with_user(self.user).load_menus_root()['all_menu_ids'])
        self.assertNotIn(self.menu.id, Menu.with_user(self.user)._visible_menu_ids())
        with self.assertRaises(AccessError):
            self.target.read(['name'])
        self.assertFalse(self.Partner.has_access('read'))

    def test_menu_with_server_action(self):
        action = self.env['ir.actions.server'].create({
            'name': 'Probe', 'model_id': self.env['ir.model']._get_id('res.partner'), 'state': 'code', 'code': ''})
        menu = self.env['ir.ui.menu'].create({
            'name': 'Probe server', 'parent_id': self.app.id, 'action': f'ir.actions.server,{action.id}'})
        self.assertIn(menu.id, self.menus())
        self.profile(model_rule_ids=self.model_rule(no_read=True))
        self.assertNotIn(menu.id, self.menus())

    def test_menus_follow_the_company(self):
        company = self.env['res.company'].create({'name': 'Second company'})
        self.user.company_ids |= company
        self.profile(company_ids=[Command.set(company.ids)], hidden_menu_ids=[Command.set(self.menu.ids)])
        Menu = self.env['ir.ui.menu'].with_user(self.user)
        first = Menu.with_context(allowed_company_ids=self.user.company_id.ids)
        second = Menu.with_context(allowed_company_ids=company.ids)
        self.assertIn(self.menu.id, first.load_menus(False))
        self.assertNotIn(self.menu.id, second.load_menus(False))
        self.assertIn(self.menu.id, first.load_menus(False))

    def test_administrator_keeps_the_app(self):
        admin = self.env.ref('base.user_admin')
        own = self.env.ref('user_access_studio.menu_access_studio_root')
        self.profile(user_ids=[Command.set(admin.ids)], hidden_menu_ids=[Command.set((own | self.menu).ids)])
        self.assertIn(own.id, self.menus(admin))
        self.assertNotIn(self.menu.id, self.menus(admin))

    def test_standard_buttons(self):
        self.profile(model_rule_ids=self.model_rule(
            is_readonly=True, no_copy=True, no_import=True, no_export=True, no_archive=True))
        arch, result = self.view()
        for name in ('create', 'edit', 'delete'):
            self.assertEqual(arch.get(name), 'False')
        self.assertEqual(arch.get('duplicate'), '0')
        self.assertEqual(arch.get('import'), '0')
        self.assertEqual(arch.get('export_xlsx'), '0')
        self.assertTrue(self.Partner.fields_get(['active'])['active']['readonly'])
        arch, result = self.view(user=self.twin)
        self.assertFalse(arch.get('create') or arch.get('duplicate') or arch.get('export_xlsx'))

    def test_hidden_field_in_views(self):
        self.profile(field_rule_ids=self.field_rule('ref') + self.field_rule('city', 'readonly')
                     + self.field_rule('function', 'required'))
        arch, result = self.view()
        self.assertEqual({node.get('invisible') for node in arch.xpath("//field[@name='ref'] | //label[@for='ref']")}, {'1'})
        self.assertEqual(arch.xpath("//list/field[@name='ref']")[0].get('column_invisible'), '1')
        self.assertEqual(arch.xpath("//field[@name='city']")[0].get('readonly'), '1')
        self.assertEqual(arch.xpath("//field[@name='function']")[0].get('required'), '1')
        description = result['models']['res.partner']['fields']['ref']
        self.assertFalse(description['searchable'] or description['exportable'] or description['groupable'])
        arch, result = self.view('search')
        self.assertFalse(arch.xpath("//field[@name='ref']"))
        self.assertEqual(arch.xpath("//filter[@name='with_ref']")[0].get('invisible'), '1')
        self.assertFalse(arch.xpath("//filter[@name='people']")[0].get('invisible'))

    def test_view_elements(self):
        model = self.env['ir.model']._get('res.partner')
        items = self.env['access.studio.view.item']._scan(model)
        self.assertEqual(len(items), len(self.env['access.studio.view.item']._scan(model)), "no duplicates")
        chosen = items.filtered(lambda item: item.label in ('Probe button', 'Probe tab', 'Named tab', 'People', 'City'))
        self.assertEqual(set(chosen.mapped('kind')), {'button', 'tab', 'filter', 'group'})
        self.profile(view_rule_ids=[Command.create({
            'model_id': model.id, 'item_ids': [Command.set(chosen.ids)]})])
        arch, _result = self.view()
        self.assertEqual(arch.xpath("//header/button")[0].get('invisible'), '1')
        self.assertEqual({page.get('invisible') for page in arch.xpath('//page')}, {'1'})
        arch, _result = self.view('search')
        for name in ('people', 'group_city'):
            self.assertEqual(arch.xpath(f"//filter[@name='{name}']")[0].get('invisible'), '1')
        arch, _result = self.view(user=self.twin)
        self.assertFalse(arch.xpath("//header/button")[0].get('invisible'))

    def test_tab_label_in_another_language(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.form.with_context(lang='fr_FR').update_field_translations(
            'arch_db', {'fr_FR': {'Probe tab': 'Onglet sonde'}})
        model = self.env['ir.model']._get('res.partner')
        item = self.env['access.studio.view.item']._scan(model).filtered(lambda item: item.label == 'Probe tab')
        self.profile(view_rule_ids=[Command.create({
            'model_id': model.id, 'item_ids': [Command.set(item.ids)]})])
        self.user.lang = 'fr_FR'
        result = self.Partner.with_context(lang='fr_FR').get_views([(False, 'form')])
        page = etree.fromstring(result['views']['form']['arch']).xpath("//page[@string='Onglet sonde']")
        self.assertEqual(page[0].get('invisible'), '1')

    def test_chatter(self):
        self.assertTrue(self.view()[0].xpath('//chatter'))
        self.profile(hide_chatter=True)
        self.assertFalse(self.view()[0].xpath('//chatter'))

    def test_reports_and_actions(self):
        partner_model = self.env['ir.model']._get('res.partner')
        action = self.env['ir.actions.server'].create({
            'name': 'Probe action', 'model_id': partner_model.id, 'binding_model_id': partner_model.id,
            'state': 'code', 'code': "record.write({'function': 'Ran'})"})
        self.env['ir.ui.view'].create({
            'name': 'probe', 'type': 'qweb', 'key': 'user_access_studio.probe_report', 'arch': '<t><p>Probe</p></t>'})
        report = self.env['ir.actions.report'].create({
            'name': 'Probe report', 'model': 'res.partner', 'report_type': 'qweb-html',
            'report_name': 'user_access_studio.probe_report', 'binding_model_id': partner_model.id})

        def toolbar(user=None):
            bar = self.view(user=user)[1]['views']['form']['toolbar']
            return {item['name'] for key in ('print', 'action') for item in bar.get(key, [])}

        self.assertLessEqual({'Probe action', 'Probe report'}, toolbar())
        self.profile(hidden_report_ids=[Command.set(report.ids)], hidden_action_ids=[Command.set(action.ids)])
        self.assertFalse({'Probe action', 'Probe report'} & toolbar())
        self.assertLessEqual({'Probe action', 'Probe report'}, toolbar(self.twin))
        with self.assertRaises(AccessError):
            self.env['ir.actions.report'].with_user(self.user)._render_qweb_html(report.report_name, self.partner.ids)
        self.env['ir.actions.report'].with_user(self.twin)._render_qweb_html(report.report_name, self.partner.ids)
        context = {'active_model': 'res.partner', 'active_id': self.partner.id, 'active_ids': self.partner.ids}
        with self.assertRaises(AccessError):
            action.with_user(self.user).with_context(**context).run()
        action.with_user(self.twin).with_context(**context).run()
        self.assertEqual(self.partner.function, 'Ran')
