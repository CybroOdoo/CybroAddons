from odoo import api, models
from odoo.exceptions import UserError

ACTION_FIELDS = ('name', 'view_mode', 'domain', 'context', 'help', 'limit')


class StudioMenuManager(models.AbstractModel):
    _name = 'studio.menu.manager'
    _inherit = ['studio.community.mixin']
    _description = "Studio Menu Manager"

    @api.model
    def get_menus(self):
        """ Return every menu as a flat list, ordered as displayed. """
        self._check_studio_access()
        menus = self.env['ir.ui.menu'].search([], order='sequence, id')
        xml_ids = menus._get_external_ids()
        actions = self.env['ir.actions.act_window'].browse(
            menu.action.id for menu in menus if menu.action and menu.action._name == 'ir.actions.act_window'
        )
        models_by_action = {action.id: action.res_model for action in actions}
        return [{
            'id': menu.id,
            'name': menu.name,
            'parent_id': menu.parent_id.id,
            'sequence': menu.sequence,
            'web_icon': menu.web_icon or '',
            'has_icon_image': bool(menu.web_icon_data),
            'action_model': menu.action._name if menu.action else False,
            'action_id': menu.action.id if menu.action else False,
            'res_model': models_by_action.get(menu.action.id, False) if menu.action else False,
            'is_standard': bool(xml_ids.get(menu.id)),
        } for menu in menus]

    @api.model
    def create_menu(self, values):
        """ Create a menu, optionally opening the records of ``values['model']``. """
        self._check_studio_access()
        name = (values.get('name') or '').strip()
        if not name:
            raise UserError(self.env._("A menu needs a name."))
        vals = {'name': name, 'parent_id': values.get('parent_id') or False, 'sequence': 100}
        action = self._get_menu_action(values, name)
        if action:
            vals['action'] = f'{action._name},{action.id}'
        if values.get('web_icon') and not vals['parent_id']:
            vals['web_icon'] = values['web_icon']
        menu = self.env['ir.ui.menu'].create(vals)
        self._log_studio_change('menu', self.env._("Menu %s created", name))
        return menu.id

    @api.model
    def update_menu(self, menu_id, values):
        self._check_studio_access()
        menu = self._get_menu(menu_id)
        vals = {}
        if 'name' in values:
            if not (values['name'] or '').strip():
                raise UserError(self.env._("A menu needs a name."))
            vals['name'] = values['name'].strip()
        if 'web_icon' in values:
            vals['web_icon'] = values['web_icon'] or False
        if 'model' in values or 'action_id' in values:
            action = self._get_menu_action(values, vals.get('name') or menu.name)
            vals['action'] = f'{action._name},{action.id}' if action else False
        if vals:
            menu.write(vals)
            self._log_studio_change('menu', self.env._("Menu %s updated", menu.name))
        return True

    @api.model
    def move_menu(self, menu_id, parent_id, ordered_ids):
        """ Move a menu under ``parent_id`` and resequence its new siblings. """
        self._check_studio_access()
        menu = self._get_menu(menu_id)
        Menu = self.env['ir.ui.menu']
        parent = Menu.browse(parent_id).exists() if parent_id else Menu
        if parent and (parent == menu or menu in Menu.search([('id', 'parent_of', parent.id)])):
            raise UserError(self.env._("A menu cannot be moved into itself."))
        if menu.parent_id != parent:
            menu.parent_id = parent
        siblings = Menu.browse(ordered_ids).exists()
        for sequence, sibling in enumerate(siblings, start=1):
            if sibling.parent_id == parent and sibling.sequence != sequence * 10:
                sibling.sequence = sequence * 10
        self._log_studio_change('menu', self.env._("Menu %s moved", menu.name))
        return True

    @api.model
    def delete_menu(self, menu_id):
        """ Delete a menu and its submenus. The actions they open are kept. """
        self._check_studio_access()
        menu = self._get_menu(menu_id)
        name = menu.name
        Menu = self.env['ir.ui.menu'].with_context(active_test=False)
        Menu.search([('id', 'child_of', menu.id)]).unlink()
        self._log_studio_change('menu', self.env._("Menu %s deleted", name))
        return True

    @api.model
    def get_action(self, action_id):
        self._check_studio_access()
        action = self._get_action(action_id)
        values = action.read(ACTION_FIELDS)[0]
        values['res_model'] = action.res_model
        return values

    @api.model
    def update_action(self, action_id, values):
        self._check_studio_access()
        action = self._get_action(action_id)
        vals = {key: values[key] for key in ACTION_FIELDS if key in values}
        if 'view_mode' in vals:
            modes = [mode for mode in (vals['view_mode'] or '').split(',') if mode]
            if not modes:
                raise UserError(self.env._("An action needs at least one view."))
            vals['view_mode'] = ','.join(modes)
        if vals:
            action.write(vals)
            self._log_studio_change(
                'menu', self.env._("Action %s updated", action.name), model=action.res_model,
            )
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _get_menu(self, menu_id):
        menu = self.env['ir.ui.menu'].browse(menu_id).exists()
        if not menu:
            raise UserError(self.env._("This menu does not exist anymore."))
        return menu

    @api.model
    def _get_action(self, action_id):
        action = self.env['ir.actions.act_window'].browse(action_id).exists()
        if not action:
            raise UserError(self.env._("This action does not exist anymore."))
        return action

    @api.model
    def _get_menu_action(self, values, name):
        """ Return the action a menu opens: the given one, or a window action
        on ``values['model']``, reused when the model already has one. """
        Action = self.env['ir.actions.act_window']
        if values.get('action_id'):
            return self._get_action(values['action_id'])
        model = values.get('model')
        if not model:
            return Action
        self._get_studio_model(model)
        action = Action.search([('res_model', '=', model), ('target', '=', 'current')], limit=1)
        return action or Action.create({'name': name, 'res_model': model, 'view_mode': 'list,form'})
