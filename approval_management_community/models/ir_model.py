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
import inspect
import re
import textwrap

from odoo import api, models

from .approval_management_request import OPEN_DOMAIN

VIEW_TYPES = ('form', 'list', 'kanban')
WINDOW_NAMES = re.compile(r'^(action_)?(view|open|see|show|preview|print)_')
# code that builds a window, a report or a link
WINDOW_CODE = re.compile(
    r"""ir\.actions\.(act_window|act_url|report)\b|\b(_for_xml_id|_get_records_action|report_action)\(""")
# code that also changes something: it writes, sets a field, or calls a method without using its result
CHANGING_CODE = re.compile(
    r"""\.(write|create|unlink|copy|message_post)\(|^\s*\w+(\.\w+)+\s*=[^=]|"""
    r"""^\s*[\w.]+\.(?!(\w*(ensure|check)\w*|get|filtered|pop|update|append|extend)\()\w+\(([^\n]*\))?$""",
    re.MULTILINE)


class IrModel(models.Model):
    _inherit = 'ir.model'
    _description = 'Models'

    @api.ondelete(at_uninstall=True)
    def _unlink_archive_approval_flows(self):
        """Keep the approval history when an app or a document type is removed, but wait for nothing any more."""
        names = self.mapped('model')
        if 'approval.management.flow' in names:
            return  # this module itself is uninstalled
        # sudo: who removes an app need not be an approval administrator
        self.env['approval.management.flow'].sudo().search([('model_id', 'in', self.ids)]).active = False
        self.env['approval.management.request'].sudo().search([
            ('res_model', 'in', names), *OPEN_DOMAIN,
        ])._close_without_document()

    def _get_approval_buttons(self):
        """List what a user can click on the documents of this model and what an approval can wait for.

        :return: list of dicts with ``key`` (``method:<name>`` or ``action:<id>``), ``label``, ``places`` and
            ``opens_window``, true when the button seems to do nothing but open a window
        """
        self.ensure_one()
        # sudo: an approval administrator cannot read views and server actions
        model = self.sudo()
        if model.model not in self.env:
            return []
        buttons = {}
        for view_type, arch in model._get_button_views():
            for node in arch.xpath("//button[@name][@type] | //a[@name][@type]"):
                key = model._get_button_key(node)
                if not key:
                    continue
                button = buttons.setdefault(key, {'key': key, 'labels': [], 'places': []})
                text = (node.get('string') or ' '.join(node.itertext()).strip() or node.get('title')
                        or node.get('aria-label') or node.get('help') or '')
                label = textwrap.shorten(text, 60, placeholder='...')
                if label and label not in button['labels']:
                    button['labels'].append(label)
                if view_type not in button['places']:
                    button['places'].append(view_type)
        for action in model.env['ir.actions.server'].search([
            ('binding_model_id', '=', model.id), ('binding_type', '=', 'action'),
        ]):
            button = buttons.setdefault(
                'action:%d' % action.id, {'key': 'action:%d' % action.id, 'labels': [action.name], 'places': []})
            button['places'].append('menu')
        return [{
            'key': button['key'],
            'label': ' / '.join(button['labels']) or button['key'].split(':')[1].replace('_', ' ').capitalize(),
            'places': button['places'],
            'opens_window': model._only_opens_window(button['key']),
        } for button in buttons.values()]

    def _get_button_views(self):
        """Yield the type and the complete structure of every main form, list and kanban view of the model."""
        views = self.env['ir.ui.view'].search([
            ('model', '=', self.model), ('type', 'in', VIEW_TYPES), ('mode', '=', 'primary'),
        ])
        for view in views:
            yield view.type, self.env[self.model]._get_view(view.id, view.type)[0]

    def _get_button_key(self, node):
        """Return the key of a button in a view, or ``None`` when no approval can wait for it."""
        in_other_model = any(parent.tag in ('field', 'groupby') for parent in node.iterancestors())
        in_button_box = any(parent.get('name') == 'button_box' for parent in node.iterancestors())
        hidden = node.get('invisible') in ('1', 'True') or node.get('column_invisible') in ('1', 'True')
        if in_other_model or in_button_box or hidden or 'oe_stat_button' in (node.get('class') or ''):
            return None
        name = node.get('name')
        if node.get('type') == 'object':
            method = getattr(self.env.registry[self.model], name, None)
            if (name.startswith('_') or not callable(method) or getattr(method, '_api_model', False)
                    or getattr(method, '_api_private', False)):
                return None
            return 'method:%s' % name
        if node.get('type') == 'action':
            action = self.env.ref(name, raise_if_not_found=False) if not name.isdecimal() else (
                self.env['ir.actions.actions'].browse(int(name)).exists())
            if not action or action.type != 'ir.actions.server':
                return None
            return 'action:%d' % action.id
        return None

    def _only_opens_window(self, button_key):
        """Guess from its name and its code whether a button does nothing but open a window, a report or a link.

        The answer only shortens the list of buttons offered to the administrator. It has no influence on what is
        held, and in doubt a button is offered.
        """
        kind, name = button_key.split(':')
        if kind == 'method':
            return self._method_only_opens_window(name)
        action = self.env['ir.actions.server'].browse(int(name))
        code = action.code or ''
        if action.state != 'code' or CHANGING_CODE.search(code):
            return False
        methods = re.findall(r'\.(?!with_)(\w+)\(', code)
        return bool(WINDOW_CODE.search(code)) or (
            bool(methods) and all(self._method_only_opens_window(method) for method in methods))

    def _method_only_opens_window(self, method_name):
        if WINDOW_NAMES.match(method_name):
            return True
        functions = [
            vars(model_class)[method_name] for model_class in self.env.registry[self.model].mro()
            if method_name in vars(model_class)
        ]
        try:
            code = '\n'.join(inspect.getsource(inspect.unwrap(function)) for function in functions)
        except (OSError, TypeError):
            return False
        return bool(WINDOW_CODE.search(code)) and not CHANGING_CODE.search(code)
