# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, models
from odoo.tools import SQL
from odoo.tools.sql import column_exists

# pharma_dispatch and pharma_distribution each ship the four standard
# storage classes. With both installed, products and locations could point at
# different copies of the same class, so nothing matched. Keep one record per
# class: the dispatch one, which the other module's ID is then pointed at.
DUPLICATE_STANDARD_CLASSES = (
    ('pharma_dispatch.storage_class_ambient',
     'pharma_distribution.storage_category_ambient'),
    ('pharma_dispatch.storage_class_cool',
     'pharma_distribution.storage_category_controlled_cool'),
    ('pharma_dispatch.storage_class_cold',
     'pharma_distribution.storage_category_cold'),
    ('pharma_dispatch.storage_class_frozen',
     'pharma_distribution.storage_category_frozen'),
)


class StockStorageCategory(models.Model):
    """Merge the standard storage classes shipped twice by the pharma apps."""
    _inherit = 'stock.storage.category'

    @api.model
    def _pharma_merge_duplicate_classes(self):
        """Point everything that uses a duplicate standard class at the kept
        one, then delete the duplicate."""
        merged = self.browse()
        for keep_xmlid, dup_xmlid in DUPLICATE_STANDARD_CLASSES:
            keep = self.env.ref(keep_xmlid, raise_if_not_found=False)
            dup = self.env.ref(dup_xmlid, raise_if_not_found=False)
            if not keep or not dup or keep == dup:
                continue
            self._pharma_repoint_class(dup, keep)
            merged |= dup
        if merged:
            self.env.invalidate_all()
            merged.unlink()
        return merged.ids

    @api.model
    def _pharma_repoint_class(self, dup, keep):
        """Move every stored reference to ``dup`` onto ``keep``, including the
        external IDs, so both modules keep finding their record."""
        self.env.flush_all()
        cr = self.env.cr
        ref_fields = self.env['ir.model.fields'].sudo().search([
            ('relation', '=', self._name),
            ('ttype', 'in', ('many2one', 'many2many')),
            ('store', '=', True),
        ])
        for ref in ref_fields:
            model = self.env.get(ref.model)
            field = model is not None and model._fields.get(ref.name)
            if not field or not field.store or model._abstract or not model._auto:
                continue
            if field.type == 'many2one':
                if not column_exists(cr, model._table, field.name):
                    continue
                cr.execute(SQL(
                    "UPDATE %(table)s SET %(col)s = %(keep)s WHERE %(col)s = %(dup)s",
                    table=SQL.identifier(model._table), col=SQL.identifier(field.name),
                    keep=keep.id, dup=dup.id))
            else:
                rel, col = SQL.identifier(field.relation), SQL.identifier(field.column2)
                other = SQL.identifier(field.column1)
                cr.execute(SQL(
                    """INSERT INTO %(rel)s (%(other)s, %(col)s)
                       SELECT %(other)s, %(keep)s FROM %(rel)s WHERE %(col)s = %(dup)s
                       ON CONFLICT DO NOTHING""",
                    rel=rel, other=other, col=col, keep=keep.id, dup=dup.id))
                cr.execute(SQL("DELETE FROM %(rel)s WHERE %(col)s = %(dup)s",
                               rel=rel, col=col, dup=dup.id))
        cr.execute(SQL(
            "UPDATE ir_model_data SET res_id = %s WHERE model = %s AND res_id = %s",
            keep.id, self._name, dup.id))
        # env.ref() caches its lookups.
        self.env.transaction.invalidate_ormcache()
