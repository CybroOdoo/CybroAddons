#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author:Abhijith CK(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class HrEmployee(models.Model):
    """This class inherits from 'hr.employee' and
    extends it with additional fields and methods.
    """
    _inherit = 'hr.employee'

    entry_checklist_ids = fields.Many2many(
        'employee.checklist',
        'employee_entry_checklist_rel',
        'employee_id',
        'checklist_id',
        string='Entry Process',
        domain=[('document_type', '=', 'entry')],
        help="Checklists to enable entry process",
    )
    exit_checklist_ids = fields.Many2many(
        'employee.checklist',
        'employee_exit_checklist_rel',
        'employee_id',
        'checklist_id',
        string='Exit Process',
        domain=[('document_type', '=', 'exit')],
        help="Checklists to enable exit process",
    )
    entry_progress = fields.Float(
        compute='_compute_entry_progress',
        store=True,
        default=0.0,
        help='Entry progress percentage of employee',
    )
    exit_progress = fields.Float(
        compute='_compute_exit_progress',
        store=True,
        default=0.0,
        help='Exit progress percentage of employee',
    )
    maximum_rate = fields.Integer(
        default=100,
        help="Maximum rate of the progress percentage",
    )
    check_list_enable = fields.Boolean(
        string='Checklist Enable',
        compute='_compute_check_list_enable',
        help='Whether checklist progress is enabled in kanban view',
    )

    def _compute_check_list_enable(self):
        """Compute whether checklist progress is enabled in Kanban."""
        param = self.env['ir.config_parameter'].sudo().get_param(
            'employee_check_list.enable_checklist', False,
        )
        is_enabled = str(param).lower() in ('true', '1') if param else False
        for rec in self:
            rec.check_list_enable = is_enabled

    @api.depends('exit_checklist_ids')
    def _compute_exit_progress(self):
        """Calculate the exit progress for an employee."""
        total_len = self.env['employee.checklist'].search_count(
            [('document_type', '=', 'exit')],
        )
        for each in self:
            exit_len = len(each.exit_checklist_ids)
            if total_len:
                each.exit_progress = round((exit_len * 100) / total_len, 2)
            else:
                each.exit_progress = 0.0

    @api.depends('entry_checklist_ids')
    def _compute_entry_progress(self):
        """Calculate the entry progress for an employee."""
        total_len = self.env['employee.checklist'].search_count(
            [('document_type', '=', 'entry')],
        )
        for each in self:
            entry_len = len(each.entry_checklist_ids)
            if total_len:
                each.entry_progress = round((entry_len * 100) / total_len, 2)
            else:
                each.entry_progress = 0.0


class HrEmployeeDocument(models.Model):
    """This class inherits from 'hr.employee.document' and adds custom logic
    for document creation and deletion.
    """
    _inherit = 'hr.employee.document'

    @api.model_create_multi
    def create(self, vals_list):
        """Create new employee documents and update associated checklists."""
        results = super().create(vals_list)
        for doc in results:
            if doc.document_id.document_type == 'entry':
                doc.employee_id.write(
                    {'entry_checklist_ids': [(4, doc.document_id.id)]},
                )
            elif doc.document_id.document_type == 'exit':
                doc.employee_id.write(
                    {'exit_checklist_ids': [(4, doc.document_id.id)]},
                )
        return results

    def unlink(self):
        """Delete employee documents and update the associated checklists."""
        for doc in self:
            if doc.document_id.document_type == 'entry':
                doc.employee_id.write(
                    {'entry_checklist_ids': [(3, doc.document_id.id)]},
                )
            elif doc.document_id.document_type == 'exit':
                doc.employee_id.write(
                    {'exit_checklist_ids': [(3, doc.document_id.id)]},
                )
        return super().unlink()


class EmployeeChecklist(models.Model):
    """This class inherits from 'employee.checklist' and extends it with
    inverse fields and employee progress recomputation.
    """
    _inherit = 'employee.checklist'

    entry_obj_ids = fields.Many2many(
        'hr.employee',
        'employee_entry_checklist_rel',
        'checklist_id',
        'employee_id',
        string='Entry Employees',
    )
    exit_obj_ids = fields.Many2many(
        'hr.employee',
        'employee_exit_checklist_rel',
        'checklist_id',
        'employee_id',
        string='Exit Employees',
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Create checklist records and recompute employee progress."""
        records = super().create(vals_list)
        records._recompute_employee_progress()
        return records

    def write(self, vals):
        """Update checklist records and recompute employee progress."""
        res = super().write(vals)
        if 'document_type' in vals:
            self._recompute_employee_progress()
        return res

    def unlink(self):
        """Unlink checklist records and recompute employee progress."""
        res = super().unlink()
        self._recompute_employee_progress()
        return res

    def _recompute_employee_progress(self):
        """Trigger recomputation of employee progress."""
        employees = self.env['hr.employee'].search(
            [('active', 'in', [True, False])],
        )
        if employees:
            employees._compute_entry_progress()
            employees._compute_exit_progress()
            self.env.add_to_compute(
                self.env['hr.employee']._fields['entry_progress'], employees,
            )
            self.env.add_to_compute(
                self.env['hr.employee']._fields['exit_progress'], employees,
            )
