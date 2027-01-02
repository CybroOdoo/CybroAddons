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
import re

from odoo import models

from .access_studio_view_rule import node_key


class IrUiView(models.Model):
    """Adapt the views to the access profiles of the user."""
    _inherit = 'ir.ui.view'

    def _postprocess_access_rights(self, tree):
        rules = self.env['access.studio.profile']._get_rules()
        if not rules:
            return super()._postprocess_access_rights(tree)
        # the sub-views of a form are views of their own model
        views = [(node, node.get('model_access_rights'))
                 for node in tree.xpath('//*[@model_access_rights]') if node.tag != 'field']
        tree = super()._postprocess_access_rights(tree)
        owner = {node: model_name for node, model_name in views}
        for view, model_name in views:
            model = self.env[model_name]
            self._access_studio_view_options(view, rules['denied'].get(model_name, {}))
            hidden = model._access_studio_fields('hidden')
            readonly = model._access_studio_fields('readonly')
            required = model._access_studio_fields('required')
            items = rules['view_items'].get(model_name, ())
            if not (hidden or readonly or required or items):
                continue
            for node in list(view.iter('field', 'label', 'button', 'page', 'filter')):
                if next(parent for parent in node.iterancestors() if parent in owner) is not view:
                    continue
                if node.tag == 'field':
                    self._access_studio_field_node(node, view, hidden, readonly, required)
                elif node.tag == 'label':
                    if node.get('for') in hidden:
                        node.set('invisible', '1')
                elif node_key(node) in items or (
                        node.tag == 'filter' and self._access_studio_uses(node, hidden)):
                    node.set('invisible', '1')
                    if view.tag == 'list':
                        node.set('column_invisible', '1')
        if rules['hide_chatter']:
            for node in tree.xpath("//chatter | //div[hasclass('oe_chatter')]"):
                node.getparent().remove(node)
        return tree

    def _access_studio_view_options(self, view, denied):
        """Remove the standard buttons of operations refused by the server."""
        if 'copy' in denied:
            view.set('duplicate', '0')
        if 'import' in denied:
            view.set('import', '0')
        if 'export' in denied:
            view.set('export_xlsx', '0')
            view.set('access_studio_no_export', '1')

    def _access_studio_field_node(self, node, view, hidden, readonly, required):
        name = node.get('name')
        if name in hidden:
            if view.tag in ('search', 'pivot', 'graph'):
                node.getparent().remove(node)
                return
            # kept but invisible: other parts of the view may refer to it
            node.set('invisible', '1')
            node.attrib.pop('required', None)
            if view.tag == 'list':
                node.set('column_invisible', '1')
            return
        if name in readonly:
            node.set('readonly', '1')
        elif name in required and view.tag != 'search':
            node.set('required', '1')

    def _access_studio_uses(self, node, names):
        """Whether a search filter mentions one of the fields."""
        text = f"{node.get('domain') or ''} {node.get('context') or ''} {node.get('date') or ''}"
        return any(re.search(rf"\b{re.escape(name)}\b", text) for name in names)
