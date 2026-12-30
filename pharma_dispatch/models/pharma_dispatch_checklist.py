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
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from .dispatch_tools import internal_write, is_internal_write
from .pharma_dispatch_checklist_template import CHECK_TYPES, SECTIONS, SEVERITIES

# Set by the checklist's own buttons only.
CHECKLIST_WORKFLOW_FIELDS = {
    'state', 'checked_by', 'checked_on', 'overridden', 'overridden_by',
    'shipment_id', 'template_id', 'temperature_controlled', 'temperature_summary',
}

# What the person doing the check enters on a check line. Everything else
# (severity, limits, type, photo rule, result, checklist) is copied from the
# template, or computed, and must not change: a failed check could otherwise
# be turned into a pass by lowering its severity or widening its limits.
CHECKLIST_LINE_ANSWER_FIELDS = {
    'answer', 'value_numeric', 'value_entered', 'value_text', 'photo', 'remarks',
}


class PharmaDispatchChecklist(models.Model):
    """Pre-loading check of one vehicle for one shipment.

    A failed critical check rejects the vehicle: the shipment needs another
    vehicle and a new checklist. A failed major check can be overridden by
    QA with a reason. Minor failures are only recorded.
    """
    _name = 'pharma.dispatch.checklist'
    _description = 'Dispatch Checklist'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(required=True, copy=False, readonly=True, default='New')
    shipment_id = fields.Many2one('pharma.shipment',                                   required=True, readonly=True, index=True,
                                  ondelete='cascade')
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    partner_id = fields.Many2one(related='shipment_id.partner_id', string='Customer')
    shipment_state = fields.Selection(related='shipment_id.state', string='Shipment Status')
    picking_ids = fields.Many2many(related='shipment_id.picking_ids', string='Delivery Orders')
    template_id = fields.Many2one('pharma.dispatch.checklist.template',
readonly=True)
    vehicle_number = fields.Char(required=True,
                                 tracking=True)
    temperature_controlled = fields.Boolean(string='Cold Chain', readonly=True)
    temperature_summary = fields.Char(
        string='Temperature Classes', readonly=True,
        help='Temperature classes of the shipment when the checklist was started.')
    state = fields.Selection([
        ('in_progress', 'In Progress'),
        ('passed', 'Passed'),
        ('failed', 'Failed'),
        ('rejected', 'Vehicle Rejected'),
        ('cancelled', 'Cancelled'),
    ], default='in_progress', required=True, readonly=True, tracking=True,
        copy=False)
    line_ids = fields.One2many('pharma.dispatch.checklist.line', 'checklist_id',
                               string='Checks')
    checked_by = fields.Many2one('res.users', readonly=True, copy=False)
    checked_on = fields.Datetime(readonly=True, copy=False)
    failed_critical_count = fields.Integer(compute='_compute_failures')
    failed_major_count = fields.Integer(compute='_compute_failures')
    failed_minor_count = fields.Integer(compute='_compute_failures')
    overridden = fields.Boolean(readonly=True, copy=False, tracking=True)
    override_reason = fields.Text(copy=False)
    overridden_by = fields.Many2one('res.users', readonly=True, copy=False)

    @api.depends('line_ids.result', 'line_ids.severity')
    def _compute_failures(self):
        for checklist in self:
            failed = checklist.line_ids.filtered(lambda line: line.result == 'fail')
            checklist.failed_critical_count = len(
                failed.filtered(lambda line: line.severity == 'critical'))
            checklist.failed_major_count = len(
                failed.filtered(lambda line: line.severity == 'major'))
            checklist.failed_minor_count = len(
                failed.filtered(lambda line: line.severity == 'minor'))

    @api.model_create_multi
    def create(self, vals_list):
        """Checklists are started from their shipment."""
        if not (self.env.su or is_internal_write()):
            raise UserError(self.env._('Start the checklist from its shipment.'))
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'pharma.dispatch.checklist') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        """The result, who checked and any QA override are set by the buttons."""
        forced = CHECKLIST_WORKFLOW_FIELDS.intersection(vals)
        if forced and not (self.env.su or is_internal_write()):
            raise AccessError(self.env._(
                'The result of a checklist is set by Complete and QA Override (%s).',
                ', '.join(sorted(forced))))
        if 'vehicle_number' in vals and self.filtered(lambda c: c.state != 'in_progress') \
                and not self.env.su:
            raise UserError(self.env._('The vehicle of a completed checklist cannot change.'))
        if 'override_reason' in vals and not (self.env.su or is_internal_write()):
            if self.filtered(lambda c: c.state != 'failed'):
                raise UserError(self.env._(
                    'The override reason is entered on a failed checklist only.'))
        return super().write(vals)

    @api.model
    def _prepare_lines(self, template, shipment):
        """Checks of the template that apply to the shipment. A reading checked
        against the shipment range is asked once per cold-chain class, with
        that class's range."""
        cold = shipment.temperature_controlled
        classes = shipment.delivery_ids.filtered('is_cold_chain').storage_class_id.sorted('pharma_temp_min')
        lines = []
        for tline in template.line_ids:
            if (tline.applies_to == 'cold_chain' and not cold) \
                    or (tline.applies_to == 'ambient' and cold):
                continue
            vals = {
                'sequence': tline.sequence,
                'section': tline.section,
                'name': tline.name,
                'instructions': tline.instructions,
                'check_type': tline.check_type,
                'severity': tline.severity,
                'min_value': tline.min_value,
                'max_value': tline.max_value,
                'unit': tline.unit,
                'photo_required': tline.photo_required,
                'log_temperature': tline.log_temperature,
            }
            if tline.check_type == 'numeric' and tline.limit_source == 'shipment':
                for storage_class in classes:
                    lines.append(fields.Command.create(dict(
                        vals, name='%s – %s %s' % (tline.name, storage_class.name,
                                                   storage_class.pharma_range_display),
                        min_value=storage_class.pharma_temp_min,
                        max_value=storage_class.pharma_temp_max,
                        storage_class_id=storage_class.id)))
                continue
            lines.append(fields.Command.create(vals))
        return lines

    def action_complete(self):
        """Close the checklist: every check answered, then pass or fail."""
        for checklist in self:
            if checklist.state != 'in_progress':
                raise UserError(self.env._('%s is already completed.', checklist.name))
            pending = checklist.line_ids.filtered(lambda line: line.result == 'pending')
            if pending:
                raise UserError(self.env._(
                    'Answer every check of %(name)s first:\n%(checks)s',
                    name=checklist.name,
                    checks='\n'.join(pending.mapped('name'))))
            missing_photo = checklist.line_ids.filtered(
                lambda line: line.photo_required and not line.photo)
            if missing_photo:
                raise UserError(self.env._(
                    'Add the photo required for:\n%s',
                    '\n'.join(missing_photo.mapped('name'))))
            if checklist.failed_critical_count:
                state = 'rejected'
            elif checklist.failed_major_count:
                state = 'failed'
            else:
                state = 'passed'
            with internal_write():
                checklist.write({'state': state, 'checked_by': self.env.user.id,
                                 'checked_on': fields.Datetime.now()})
            if state == 'passed':
                checklist._log_temperatures()
                checklist.shipment_id.message_post(body=self.env._(
                    'Pre-loading checklist %(name)s passed for vehicle %(vehicle)s: the '
                    'shipment can be dispatched.',
                    name=checklist._get_html_link(), vehicle=checklist.vehicle_number))
            elif state == 'failed':
                checklist.shipment_id.message_post(body=self.env._(
                    'Pre-loading checklist %s failed on major checks: QA override or '
                    'another vehicle needed.', checklist._get_html_link()))
            elif state == 'rejected':
                checklist.shipment_id.message_post(body=self.env._(
                    'Vehicle %(vehicle)s rejected by checklist %(name)s. '
                    'Arrange another vehicle and start a new checklist.',
                    vehicle=checklist.vehicle_number, name=checklist.name))

    def action_override(self):
        """Accept a vehicle with failed major checks (no critical failure)."""
        if not self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa'):
            raise AccessError(self.env._('Only QA can override a failed checklist.'))
        for checklist in self:
            if checklist.state != 'failed':
                raise UserError(self.env._(
                    'Only checklists failed on major checks can be overridden.'))
            if not checklist.override_reason:
                raise UserError(self.env._('Enter the reason for the override.'))
            with internal_write():
                checklist.write({'state': 'passed', 'overridden': True,
                                 'overridden_by': self.env.user.id})
            checklist._log_temperatures()
            checklist.shipment_id.message_post(body=self.env._(
                'Pre-loading checklist %(name)s overridden by QA: %(reason)s',
                name=checklist._get_html_link(), reason=checklist.override_reason))

    def action_open_shipment(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.shipment',
            'view_mode': 'form',
            'res_id': self.shipment_id.id,
        }

    def _log_temperatures(self):
        """Copy the pre-loading readings to the temperature log, each to a
        delivery of its class."""
        self.ensure_one()
        readings = self.line_ids.filtered(
            lambda entry: entry.log_temperature and entry.check_type == 'numeric')
        shipment = self.shipment_id
        if not readings or not shipment.temperature_controlled:
            return
        cold = shipment.delivery_ids.filtered('is_cold_chain')
        vals_list = []
        for line in readings:
            delivery = cold.filtered(lambda d, c=line.storage_class_id: d.storage_class_id == c)[:1] \
                if line.storage_class_id else cold[:1]
            vals_list.append({
                'shipment_id': shipment.id,
                'delivery_id': delivery.id,
                'reading_time': self.checked_on,
                'temperature': line.value_numeric,
                'source': 'manual',
                'location': self.env._('Pre-loading: %s', line.name),
            })
        self.env['pharma.shipment.temperature'].sudo().create(vals_list)


class PharmaDispatchChecklistLine(models.Model):
    _name = 'pharma.dispatch.checklist.line'
    _description = 'Dispatch Checklist Check'
    _order = 'checklist_id, sequence, id'

    checklist_id = fields.Many2one('pharma.dispatch.checklist', required=True,
                                   index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    section = fields.Selection(SECTIONS, required=True, readonly=True)
    name = fields.Char(string='Check', required=True, readonly=True)
    instructions = fields.Text(readonly=True)
    check_type = fields.Selection(CHECK_TYPES, string='Type', required=True,
                                  readonly=True)
    severity = fields.Selection(SEVERITIES, required=True, readonly=True)
    min_value = fields.Float(string='Min', digits=(6, 1), readonly=True)
    max_value = fields.Float(string='Max', digits=(6, 1), readonly=True)
    unit = fields.Char(readonly=True)
    photo_required = fields.Boolean(readonly=True)
    log_temperature = fields.Boolean(readonly=True)
    storage_class_id = fields.Many2one(
        'stock.storage.category', string='Temperature Class', readonly=True,
        help='Cold-chain class whose range this reading is checked against.')

    answer = fields.Selection([('yes', 'Yes'), ('no', 'No')], )
    value_numeric = fields.Float(string='Reading', digits=(6, 1))
    value_entered = fields.Boolean(
        help='Set once a reading is typed, so 0.0 counts as an answer.')
    value_text = fields.Char(string='Value')
    photo = fields.Image(max_width=1920, max_height=1920, attachment=True)
    remarks = fields.Char()
    result = fields.Selection([
        ('pending', 'Pending'),
        ('pass', 'Pass'),
        ('fail', 'Fail'),
    ], compute='_compute_result', store=True)

    @api.onchange('value_numeric')
    def _onchange_value_numeric(self):
        self.value_entered = True

    @api.model_create_multi
    def create(self, vals_list):
        """Checks come from the template when the checklist is started."""
        if not (self.env.su or is_internal_write()):
            raise UserError(self.env._('Checks come from the checklist template.'))
        for vals in vals_list:
            if 'value_numeric' in vals:
                vals.setdefault('value_entered', True)
        return super().create(vals_list)

    def write(self, vals):
        """Checks are answered while the checklist is in progress only; the
        check itself comes from the template."""
        forced = set(vals) - CHECKLIST_LINE_ANSWER_FIELDS
        if forced and not (self.env.su or is_internal_write()):
            raise AccessError(self.env._(
                'The checks come from the checklist template and cannot be '
                'changed (%s). Only the answers can be entered.',
                ', '.join(sorted(forced))))
        if not self.env.su and self.checklist_id.filtered(lambda c: c.state != 'in_progress'):
            raise UserError(self.env._('The checks of a completed checklist cannot change.'))
        if 'value_numeric' in vals and 'value_entered' not in vals:
            vals['value_entered'] = True
        return super().write(vals)

    @api.depends('check_type', 'answer', 'value_numeric', 'value_entered',
                 'value_text', 'min_value', 'max_value')
    def _compute_result(self):
        for line in self:
            if line.check_type == 'yes_no':
                line.result = {'yes': 'pass', 'no': 'fail'}.get(line.answer, 'pending')
            elif line.check_type == 'numeric':
                if not line.value_entered:
                    line.result = 'pending'
                elif (float_compare(line.value_numeric, line.min_value, 1) < 0
                      or float_compare(line.value_numeric, line.max_value, 1) > 0):
                    line.result = 'fail'
                else:
                    line.result = 'pass'
            else:
                line.result = 'pass' if (line.value_text or '').strip() else 'pending'
