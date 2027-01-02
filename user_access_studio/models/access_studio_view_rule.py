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

from odoo import api, fields, models

# xpath of the nodes a profile can hide, for the view itself and not for the
# list or form of a sub-record, which belongs to another model
NODES = {
    'button': "//button[@name][not(ancestor::field)]",
    'tab': "//page[not(ancestor::field)]",
    'filter': "//filter[@name]",
}


def node_key(node):
    """Return how to recognise a button, tab or filter in any view: ``(kind, name)``.

    Tabs without a name are recognised by their label.
    """
    if node.tag == 'button':
        return 'button', node.get('name')
    if node.tag == 'page':
        return ('tab', node.get('name')) if node.get('name') else ('tab_label', node.get('string'))
    return 'filter', node.get('name')


class AccessStudioViewItem(models.Model):
    """A button, tab or filter found in the views of a model."""
    _name = 'access.studio.view.item'
    _description = 'View Element'
    _order = 'kind, label, name, id'
    _rec_name = 'label'

    model_id = fields.Many2one('ir.model', required=True, index=True, ondelete='cascade')
    kind = fields.Selection([
        ('button', "Button"),
        ('tab', "Tab"),
        ('filter', "Filter"),
        ('group', "Group By"),
    ], required=True)
    name = fields.Char(help="Technical name, empty for a tab recognised by its label.")
    label = fields.Char(translate=True, required=True)

    @api.depends('kind', 'label', 'name')
    def _compute_display_name(self):
        kinds = dict(self._fields['kind']._description_selection(self.env))
        for item in self:
            item.display_name = f"{kinds.get(item.kind, '')}: {item.label}"

    def _keys(self):
        """Return the keys matching these items in the views, see :func:`node_key`."""
        keys = set()
        for item in self:
            if item.name:
                keys.add(('filter' if item.kind == 'group' else item.kind, item.name))
            else:
                translations, _context = item.get_field_translations('label')
                keys.update(('tab_label', line['value'] or line['source']) for line in translations)
                keys.add(('tab_label', item.label))
        return keys

    @api.model
    def _scan(self, model):
        """Create the missing items of ``model``, an ``ir.model`` record."""
        if model.model not in self.env:
            return self
        langs = [code for code, _name in self.env['res.lang'].get_installed()]
        views = self.env['ir.ui.view'].sudo().search([
            ('model', '=', model.model), ('mode', '=', 'primary'),
            ('type', 'in', ('form', 'list', 'kanban', 'search'))])
        found = {}
        for view in views:
            labels = {}
            for lang in dict.fromkeys(['en_US', *langs]):
                arch = view.with_context(lang=lang)._get_combined_arch()
                labels[lang] = [
                    node for xpath in NODES.values() for node in arch.xpath(xpath)]
            for index, node in enumerate(labels['en_US']):
                key = node_key(node)
                text = self._node_label(node)
                if not key[1] or not text:
                    continue
                kind = key[0].removesuffix('_label')
                if kind == 'filter' and 'group_by' in (node.get('context') or ''):
                    kind = 'group'
                found.setdefault((kind, node.get('name') or False, '' if node.get('name') else text), {
                    lang: self._node_label(nodes[index]) or text
                    for lang, nodes in labels.items() if index < len(nodes)
                })
        existing = {
            (item.kind, item.name or False, '' if item.name else item.label)
            for item in self.sudo().with_context(lang='en_US').search([('model_id', '=', model.id)])
        }
        for (kind, name, label), translations in found.items():
            if (kind, name, label) in existing:
                continue
            item = self.sudo().with_context(lang='en_US').create({
                'model_id': model.id, 'kind': kind, 'name': name, 'label': translations['en_US']})
            for lang in langs:
                if lang != 'en_US' and lang in translations:
                    item.with_context(lang=lang).label = translations[lang]
        return self.search([('model_id', '=', model.id)])

    @api.model
    def _node_label(self, node):
        text = node.get('string') or node.get('title') or node.get('help')
        if not text and node.tag != 'page':
            words = ' '.join(etree.tostring(node, method='text', encoding='unicode').split())
            text = words or ', '.join(field.get('name') for field in node.iter('field')) or node.get('name')
        return text


class AccessStudioViewRule(models.Model):
    """Buttons, tabs and filters of a model hidden by a profile."""
    _name = 'access.studio.view.rule'
    _description = 'Hidden View Elements'
    _inherit = ['access.studio.rule.mixin']

    item_ids = fields.Many2many(
        'access.studio.view.item', string="Hide", domain="[('model_id', '=', model_id)]",
        help="Hiding a button or a tab only tidies the screen. To protect the data, "
             "also restrict the model, its records or its fields.")

    @api.onchange('model_id')
    def _onchange_model_id(self):
        self.item_ids = self.item_ids.filtered(lambda item: item.model_id == self.model_id)
        if self.model_id:
            self.env['access.studio.view.item']._scan(self.model_id._origin or self.model_id)
