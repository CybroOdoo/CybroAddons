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
#############################################################################
from odoo import api, fields, models
from odoo.fields import Command


class HrEmployee(models.Model):
    """Extend hr.employee with entry and exit checklist tracking."""
    _inherit = 'hr.employee'

    entry_checklist_ids = fields.Many2many(
        'employee.checklist',
        'employee_entry_checklist_rel',
        'employee_id',
        'checklist_id',
        string='Entry Process',
        domain=[('document_type', '=', 'entry')],
        help="Checklists required for the entry process.",
    )
    exit_checklist_ids = fields.Many2many(
        'employee.checklist',
        'employee_exit_checklist_rel',
        'employee_id',
        'checklist_id',
        string='Exit Process',
        domain=[('document_type', '=', 'exit')],
        help="Checklists required for the exit process.",
    )
    entry_progress = fields.Float(
        compute='_compute_entry_progress',
        store=True,
        default=0.0,
        help="Entry progress percentage of the employee.",
    )
    exit_progress = fields.Float(
        compute='_compute_exit_progress',
        store=True,
        default=0.0,
        help="Exit progress percentage of the employee.",
    )
    maximum_rate = fields.Integer(
        default=100,
        help="Maximum rate for progress percentage calculation.",
    )
    check_list_enable = fields.Boolean(
        string='Checklist Enabled',
        compute='_compute_check_list_enable',
        help="Indicates whether checklist progress is enabled in the Kanban view.",
    )

    @api.depends()
    def _compute_check_list_enable(self):
        """Compute whether checklist progress is enabled in Kanban."""
        is_enabled = self.env['ir.config_parameter'].sudo().get_bool(
            'employee_check_list.enable_checklist', False,
        )
        for rec in self:
            rec.check_list_enable = is_enabled

    @api.depends('exit_checklist_ids')
    def _compute_exit_progress(self):
        """Calculate the exit progress percentage for an employee."""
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
        """Calculate the entry progress percentage for an employee."""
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
    """Extend hr.employee.document to update employee checklists on create/unlink."""
    _inherit = 'hr.employee.document'

    @api.model_create_multi
    def create(self, vals_list):
        """Create employee documents and link corresponding checklists."""
        results = super().create(vals_list)
        for doc in results:
            if doc.document_id.document_type == 'entry':
                doc.employee_id.write(
                    {'entry_checklist_ids': [Command.link(doc.document_id.id)]},
                )
            elif doc.document_id.document_type == 'exit':
                doc.employee_id.write(
                    {'exit_checklist_ids': [Command.link(doc.document_id.id)]},
                )
        return results

    def unlink(self):
        """Unlink employee documents and unlink corresponding checklists."""
        for doc in self:
            if doc.document_id.document_type == 'entry':
                doc.employee_id.write(
                    {'entry_checklist_ids': [Command.unlink(doc.document_id.id)]},
                )
            elif doc.document_id.document_type == 'exit':
                doc.employee_id.write(
                    {'exit_checklist_ids': [Command.unlink(doc.document_id.id)]},
                )
        return super().unlink()


class EmployeeChecklist(models.Model):
    """Extend employee.checklist to trigger employee progress recomputations."""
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
        """Trigger recomputation of employee entry and exit progress."""
        employees = self.env['hr.employee'].search(
            [('active', 'in', [True, False])],
        )
        if employees:
            self.env.add_to_compute(
                self.env['hr.employee']._fields['entry_progress'], employees,
            )
            self.env.add_to_compute(
                self.env['hr.employee']._fields['exit_progress'], employees,
            )
