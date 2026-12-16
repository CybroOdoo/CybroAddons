# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
"""Budgets 20.0.2.0.0, before the module data loads:

- the views of 20.0.1.0.0 are deleted (they use removed fields such as the
  paid date; the new views have new ids);
- planned amounts entered negative for costs become positive before the new
  check (planned amount >= 0) is added. The post-migration does the rest.
"""

OLD_VIEWS = (
    'view_account_analytic_account_form_inherit_budget', 'view_budget_post_search',
    'view_budget_post_tree', 'view_budget_post_form', 'crossovered_budget_view_form',
    'budget_budget_view_tree', 'view_budget_kanban', 'view_budget_line_search',
    'view_budget_line_tree', 'view_budget_line_form',
)


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        DELETE FROM ir_ui_view WHERE id IN (
            SELECT res_id FROM ir_model_data
             WHERE module = 'base_account_budget' AND model = 'ir.ui.view'
               AND name IN %s)""", (OLD_VIEWS,))
    cr.execute("""
        DELETE FROM ir_model_data
         WHERE module = 'base_account_budget' AND model = 'ir.ui.view'
           AND name IN %s""", (OLD_VIEWS,))
    cr.execute("UPDATE budget_lines SET planned_amount = -planned_amount "
               "WHERE planned_amount < 0")
