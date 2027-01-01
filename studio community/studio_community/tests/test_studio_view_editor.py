from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestStudioViewEditor(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(user=cls.env.ref('base.user_admin'))
        cls.Editor = cls.env['studio.view.editor']
        cls.view = cls.env['ir.ui.view'].create({
            'name': 'studio.test.partner.form',
            'model': 'res.partner',
            'type': 'form',
            'priority': 1000,
            'arch': """
                <form>
                    <sheet>
                        <group name="main">
                            <field name="name"/>
                            <field name="email"/>
                        </group>
                    </sheet>
                </form>
            """,
        })

    def _edit(self, operations):
        return self.Editor.edit_view('res.partner', 'form', self.view.id, operations)

    def _arch(self, data):
        return etree.fromstring(data['arch'])

    def test_access_is_restricted_to_studio_administrators(self):
        user = new_test_user(self.env, login='studio_plain_user', groups='base.group_user')
        with self.assertRaises(AccessError):
            self.Editor.with_user(user).get_editor_data('res.partner', 'form')
        with self.assertRaises(AccessError):
            self.env['studio.field.manager'].with_user(user).create_field(
                'res.partner', {'label': "Nope", 'type': 'char'},
            )

    def test_add_existing_field(self):
        data = self._edit([{
            'op': 'add', 'target': '/form/sheet/group/field[2]', 'position': 'after',
            'node': {'tag': 'field', 'attrs': {'name': 'phone'}},
        }])
        names = [node.get('name') for node in self._arch(data).iter('field')]
        self.assertEqual(names, ['name', 'email', 'phone'])
        self.assertTrue(data['can_undo'])
        studio_view = self.env['ir.ui.view'].browse(data['studio_view_id'])
        self.assertTrue(studio_view.is_studio_view)
        self.assertEqual(studio_view.inherit_id, self.view)
        self.assertIn("//field[@name='email']", studio_view.arch, "specs are anchored on names")

    def test_add_new_field_creates_it(self):
        data = self._edit([{
            'op': 'add', 'target': '/form/sheet/group', 'position': 'inside',
            'node': {'tag': 'field', 'attrs': {}},
            'new_field': {'label': "Loyalty Points", 'type': 'integer'},
        }])
        self.assertIn('x_loyalty_points', data['fields'])
        self.assertTrue(data['fields']['x_loyalty_points']['manual'])
        self.assertTrue(self._arch(data).xpath("//field[@name='x_loyalty_points']"))

    def test_move_remove_and_set(self):
        data = self._edit([{
            'op': 'move', 'source': '/form/sheet/group/field[2]',
            'target': '/form/sheet/group/field[1]', 'position': 'before',
        }])
        self.assertEqual([n.get('name') for n in self._arch(data).iter('field')], ['email', 'name'])

        data = self._edit([{
            'op': 'set', 'target': '/form/sheet/group/field[1]',
            'attrs': {'string': "E-mail address", 'required': '1'},
        }])
        email = self._arch(data).xpath("//field[@name='email']")[0]
        self.assertEqual(email.get('string'), "E-mail address")
        self.assertEqual(email.get('required'), '1')

        data = self._edit([{'op': 'set', 'target': '/form/sheet/group/field[1]', 'attrs': {'required': False}}])
        self.assertIsNone(self._arch(data).xpath("//field[@name='email']")[0].get('required'))

        data = self._edit([{'op': 'remove', 'target': '/form/sheet/group/field[1]'}])
        self.assertEqual([n.get('name') for n in self._arch(data).iter('field')], ['name'])

    def test_unnamed_node_is_anchored_on_named_ancestor(self):
        self._edit([{
            'op': 'add', 'target': '/form/sheet/group', 'position': 'inside',
            'node': {'tag': 'separator', 'attrs': {'string': "More"}},
        }])
        data = self._edit([{
            'op': 'set', 'target': '/form/sheet/group/separator', 'attrs': {'string': "Details"},
        }])
        studio_view = self.env['ir.ui.view'].browse(data['studio_view_id'])
        self.assertIn("//group[@name='main']/separator", studio_view.arch)
        self.assertEqual(self._arch(data).xpath("//separator")[0].get('string'), "Details")

    def _add_new_field(self, label):
        data = self._edit([{
            'op': 'add', 'target': '/form/sheet/group/field[1]', 'position': 'after',
            'node': {'tag': 'field', 'attrs': {}}, 'new_field': {'label': label, 'type': 'char'},
        }])
        return data, self._arch(data).getroottree()

    def test_delete_field_with_changes_on_it(self):
        data, tree = self._add_new_field("Studio Nickname")
        path = tree.getpath(tree.xpath("//field[@name='x_studio_nickname']")[0])
        self._edit([{'op': 'set', 'target': path, 'attrs': {'required': '1'}}])
        self._edit([{'op': 'move', 'source': path, 'target': '/form/sheet/group/field[1]', 'position': 'before'}])
        self.env['studio.field.manager'].delete_field('res.partner', 'x_studio_nickname')
        self.assertNotIn('x_studio_nickname', self.env['res.partner']._fields)
        studio_view = self.env['ir.ui.view'].browse(data['studio_view_id'])
        self.assertNotIn('x_studio_nickname', studio_view.arch)
        self.assertNotIn('x_studio_nickname', self.view.get_combined_arch())

    def test_delete_field_other_changes_are_anchored_on(self):
        _data, tree = self._add_new_field("Studio Alias")
        path = tree.getpath(tree.xpath("//field[@name='x_studio_alias']")[0])
        self._edit([{
            'op': 'add', 'target': path, 'position': 'after',
            'node': {'tag': 'field', 'attrs': {'name': 'phone'}},
        }])
        self.env['studio.field.manager'].delete_field('res.partner', 'x_studio_alias')
        self.assertNotIn('x_studio_alias', self.env['res.partner']._fields)
        names = [node.get('name') for node in etree.fromstring(self.view.get_combined_arch()).iter('field')]
        self.assertEqual(names, ['name', 'phone', 'email'], "what was placed next to the field stays")

    def test_batch_operations_use_initial_paths(self):
        data = self._edit([
            {'op': 'remove', 'target': '/form/sheet/group/field[1]'},
            {'op': 'set', 'target': '/form/sheet/group/field[2]', 'attrs': {'string': "Mail"}},
        ])
        fields = list(self._arch(data).iter('field'))
        self.assertEqual(len(fields), 1)
        self.assertEqual(fields[0].get('string'), "Mail")

    def test_undo_redo_and_reset(self):
        self._edit([{'op': 'remove', 'target': '/form/sheet/group/field[2]'}])
        data = self.Editor.undo('res.partner', 'form', self.view.id)
        self.assertEqual(len(list(self._arch(data).iter('field'))), 2)
        self.assertFalse(data['can_undo'])
        self.assertTrue(data['can_redo'])

        data = self.Editor.redo('res.partner', 'form', self.view.id)
        self.assertEqual(len(list(self._arch(data).iter('field'))), 1)
        self.assertFalse(data['can_redo'])

        data = self.Editor.reset_view('res.partner', 'form', self.view.id)
        self.assertEqual(len(list(self._arch(data).iter('field'))), 2)
        self.assertFalse(data['studio_view_id'])

    def test_new_edit_drops_redo_stack(self):
        self._edit([{'op': 'remove', 'target': '/form/sheet/group/field[2]'}])
        self.Editor.undo('res.partner', 'form', self.view.id)
        data = self._edit([{'op': 'set', 'target': '/form/sheet/group/field[1]', 'attrs': {'string': "Who"}}])
        self.assertFalse(data['can_redo'])

    @mute_logger('odoo.addons.base.models.ir_ui_view')
    def test_invalid_edit_is_rejected(self):
        with self.assertRaisesRegex(UserError, "not_a_field"):
            self._edit([{
                'op': 'add', 'target': '/form/sheet/group', 'position': 'inside',
                'node': {'tag': 'field', 'attrs': {'name': 'not_a_field'}},
            }])
        with self.assertRaisesRegex(UserError, "Invalid modifier"):
            self._edit([{
                'op': 'set', 'target': '/form/sheet/group/field[1]', 'attrs': {'invisible': 'name =='},
            }])
        with self.assertRaises(UserError):
            self._edit([{'op': 'remove', 'target': '/form'}])
        with self.assertRaises(UserError):
            self._edit([{'op': 'remove', 'target': "//field[@name='name']"}])

    def test_default_view_is_materialised_on_first_edit(self):
        model = self.env['studio.model.builder'].create_model({'name': "Studio Test Thing"})['model']
        self.env['ir.ui.view'].search([('model', '=', model), ('type', '=', 'pivot')]).unlink()
        data = self.Editor.get_editor_data(model, 'pivot')
        self.assertFalse(data['view_id'])
        data = self.Editor.edit_view(model, 'pivot', False, [{
            'op': 'add', 'target': '/pivot', 'position': 'inside',
            'node': {'tag': 'field', 'attrs': {'name': 'x_name', 'type': 'row'}},
        }])
        self.assertTrue(data['view_id'])
        self.assertTrue(self._arch(data).xpath("/pivot/field[@name='x_name']"))

    def test_delete_field_removes_it_from_views(self):
        self._edit([{
            'op': 'add', 'target': '/form/sheet/group', 'position': 'inside',
            'node': {'tag': 'field', 'attrs': {}},
            'new_field': {'label': "Temp Note", 'type': 'char'},
        }])
        self.env['studio.field.manager'].delete_field('res.partner', 'x_temp_note')
        self.assertNotIn('x_temp_note', self.env['res.partner']._fields)
        data = self.Editor.get_editor_data('res.partner', 'form', self.view.id)
        self.assertFalse(self._arch(data).xpath("//field[@name='x_temp_note']"))
