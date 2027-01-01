import io
import zipfile

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestStudioBuilders(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # run as a Studio administrator, not as the superuser: access rights matter
        cls.env = cls.env(user=cls.env.ref('base.user_admin'))

    def test_create_app_with_features(self):
        result = self.env['studio.model.builder'].create_app({
            'name': "Field Service",
            'model_name': "Studio Test Ticket",
            'icon': {'name': 'build', 'color': '#FFFFFF', 'background': '#0F766E'},
            'features': ['active', 'sequence', 'stage', 'user', 'company', 'value', 'notes'],
        })
        model = result['model']
        self.assertEqual(model, 'x_studio_test_ticket')
        Model = self.env[model]
        for fname in ('x_name', 'x_active', 'x_sequence', 'x_stage', 'x_user_id', 'x_company_id', 'x_amount'):
            self.assertIn(fname, Model._fields)
        record = Model.create({'x_name': "Fix the boiler"})
        self.assertTrue(record.x_active)
        self.assertEqual(record.x_stage, 'new')

        menu = self.env['ir.ui.menu'].browse(result['menu_id'])
        self.assertEqual(menu.web_icon, 'build,#FFFFFF,#0F766E')
        self.assertFalse(menu.parent_id)
        action = self.env['ir.actions.act_window'].browse(result['action_id'])
        self.assertEqual(action.view_mode, 'kanban,list,form')
        views = Model.get_views([(False, 'form'), (False, 'list'), (False, 'kanban'), (False, 'search')])
        self.assertEqual(set(views['views']), {'form', 'list', 'kanban', 'search'})

        accesses = self.env['ir.access'].search([('model_id.model', '=', model)])
        self.assertEqual(set(accesses.mapped('kind')), {'permission', 'restriction'})

    def test_field_types(self):
        model = self.env['studio.model.builder'].create_model({'name': "Studio Gadget"})['model']
        Fields = self.env['studio.field.manager']
        Fields.create_field(model, {
            'label': "Kind", 'type': 'selection', 'selection': [['a', "Alpha"], ['b', "Beta"]],
        })
        Fields.create_field(model, {'label': "Owner", 'type': 'many2one', 'relation': 'res.partner'})
        Fields.create_field(model, {'label': "Tags", 'type': 'many2many', 'relation': 'res.partner'})
        Fields.create_field(model, {'label': "More Tags", 'type': 'many2many', 'relation': 'res.partner'})
        Fields.create_field(model, {'label': "Price", 'type': 'monetary'})
        Fields.create_field(model, {'label': "Owner Email", 'type': 'char', 'related': 'x_owner.email'})
        Fields.create_field('res.partner', {'label': "Gadgets", 'type': 'one2many', 'relation': model})
        Model = self.env[model]
        self.assertEqual(list(Model._fields['x_kind'].selection), [('a', "Alpha"), ('b', "Beta")])
        self.assertIn('x_currency_id', Model._fields)
        self.assertNotEqual(Model._fields['x_tags'].relation, Model._fields['x_more_tags'].relation)
        self.assertEqual(self.env['res.partner']._fields['x_gadgets'].inverse_name, 'x_res_partner_id')

        partner = self.env['res.partner'].create({'name': "Gadget Owner", 'email': "owner@example.com"})
        gadget = Model.create({'x_name': "Widget", 'x_owner': partner.id, 'x_tags': [(4, partner.id)]})
        self.assertEqual(gadget.x_owner_email, "owner@example.com")

        Fields.update_field(model, 'x_kind', {
            'label': "Category", 'selection': [['b', "Bravo"], ['c', "Charlie"]],
        })
        self.assertEqual(list(self.env[model]._fields['x_kind'].selection), [('b', "Bravo"), ('c', "Charlie")])
        self.assertEqual(Fields.get_field_details(model, 'x_kind')['label'], "Category")

        with self.assertRaises(UserError):
            Fields.delete_field('res.partner', 'name')

    def test_menus(self):
        Menus = self.env['studio.menu.manager']
        root_id = Menus.create_menu({'name': "Studio Root"})
        first_id = Menus.create_menu({'name': "First", 'parent_id': root_id, 'model': 'res.partner'})
        second_id = Menus.create_menu({'name': "Second", 'parent_id': root_id})
        Menu = self.env['ir.ui.menu']
        self.assertEqual(Menu.browse(first_id).action._name, 'ir.actions.act_window')

        Menus.update_menu(second_id, {'name': "Renamed"})
        Menus.move_menu(second_id, root_id, [second_id, first_id])
        self.assertEqual(Menu.browse(root_id).child_id.sorted('sequence').ids, [second_id, first_id])
        with self.assertRaises(UserError):
            Menus.move_menu(root_id, first_id, [root_id])

        action_id = Menu.browse(first_id).action.id
        Menus.update_action(action_id, {'view_mode': 'kanban,list,form', 'domain': "[('is_company', '=', True)]"})
        self.assertEqual(Menus.get_action(action_id)['view_mode'], 'kanban,list,form')

        Menus.delete_menu(root_id)
        self.assertFalse(Menu.browse([root_id, first_id, second_id]).exists())
        self.assertTrue(any(menu['name'] for menu in Menus.get_menus()))

    def test_access_rights(self):
        model = self.env['studio.model.builder'].create_model({'name': "Studio Secret"})['model']
        Access = self.env['studio.access.manager']
        group = self.env.ref('base.group_system')
        access_id = Access.save_access(model, {'group_id': group.id, 'operation': 'dr'})
        self.assertEqual(self.env['ir.access'].browse(access_id).operation, 'rd')
        Access.save_access(model, {'id': access_id, 'operation': 'crud', 'domain': "[('create_uid', '=', user.id)]"})
        rows = Access.get_access(model)['accesses']
        self.assertEqual(len(rows), 2)
        with self.assertRaises(UserError):
            Access.save_access(model, {'id': access_id, 'domain': "[('oops'"})
        Access.delete_access(model, access_id)
        self.assertEqual(len(Access.get_access(model)['accesses']), 1)

    def test_delete_model_keeps_menus_of_other_models(self):
        Builder = self.env['studio.model.builder']
        app = Builder.create_app({'name': "Studio Depot", 'features': ['active']})
        other = Builder.create_model({'name': "Studio Depot Bay", 'parent_menu_id': app['menu_id']})
        root_menu = self.env['ir.ui.menu'].browse(app['menu_id'])
        other_menu = self.env['ir.ui.menu'].browse(other['menu_id'])

        wizard = self.env['studio.export'].create({})
        wizard.action_export()
        with zipfile.ZipFile(io.BytesIO(wizard.data.content)) as archive:
            data = etree.fromstring(archive.read('studio_customizations/data/studio_customizations.xml'))
        default = data.xpath(
            "//record[@model='ir.default'][field[@name='field_id'][@ref='field_x_studio_depot__x_active']]",
        )
        self.assertEqual(len(default), 1, "the default of x_active is exported")
        self.assertEqual(default[0].xpath("field[@name='json_value']")[0].text, 'true')

        Builder.delete_model(app['model'])
        self.assertTrue(root_menu.exists(), "the app still holds the menu of the other model")
        self.assertFalse(root_menu.action)
        self.assertEqual(other_menu.parent_id, root_menu)

    def test_many2many_tables_stay_distinct(self):
        Fields = self.env['studio.field.manager']
        label = "Related contacts of the customer of this record"
        names = [
            Fields.create_field('res.partner', {'label': label, 'type': 'many2many', 'relation': 'res.partner'})
            for _index in range(2)
        ]
        tables = {self.env['res.partner']._fields[name].relation for name in names}
        self.assertEqual(len(tables), 2)
        self.assertTrue(all(len(table) <= 63 for table in tables))

    def test_report_and_export(self):
        model = self.env['studio.model.builder'].create_model({
            'name': "Studio Parcel", 'features': ['sequence', 'date'],
        })['model']
        Reports = self.env['studio.report.builder']
        report_id = Reports.create_report(model, {'name': "Parcel Sheet", 'fields': ['x_name', 'x_date']})
        self.assertTrue(Reports.get_reports(model)[0]['is_custom'])
        record = self.env[model].create({'x_name': "Parcel 42"})
        html = self.env['ir.actions.report']._render_qweb_html(report_id, record.ids)[0]
        self.assertIn(b"Parcel 42", html)

        self.env['studio.view.editor'].edit_view('res.partner', 'list', False, [{
            'op': 'set', 'target': '/list', 'attrs': {'limit': '40'},
        }])
        wizard = self.env['studio.export'].create({})
        wizard.action_export()
        with zipfile.ZipFile(io.BytesIO(wizard.data.content)) as archive:
            names = archive.namelist()
            data = etree.fromstring(archive.read('studio_customizations/data/studio_customizations.xml'))
            manifest = archive.read('studio_customizations/__manifest__.py').decode()
        self.assertIn('studio_customizations/__manifest__.py', names)
        self.assertTrue(data.xpath("//record[@model='ir.model']/field[@name='model'][text()='x_studio_parcel']"))
        self.assertTrue(data.xpath("//record[@model='ir.model.fields']/field[@name='name'][text()='x_date']"))
        self.assertTrue(data.xpath("//record[@model='ir.ui.view']/field[@name='inherit_id']"))
        self.assertTrue(data.xpath("//menuitem[@name='Studio Parcel']"))
        self.assertTrue(data.xpath("//record[@model='ir.actions.report']"))
        self.assertIn("'base'", manifest)

        Reports.delete_report(report_id)
        self.env['studio.model.builder'].delete_model(model)
        self.assertNotIn(model, self.env)
