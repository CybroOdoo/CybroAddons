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
#############################################################################
from odoo import api, fields, models
from odoo.tools import plaintext2html


class PharmaColdReadingClashWizard(models.TransientModel):
    """Warns that an uploaded logger file has readings at times already
    recorded with a different temperature, which usually means a wrong file."""
    _name = 'pharma.cold.reading.clash.wizard'
    _description = 'Logger File Reading Clash Warning'

    import_wizard_id = fields.Many2one(
        comodel_name='pharma.cold.reading.import.wizard',
        required=True,
        readonly=True,
        ondelete='cascade',
    )
    picking_id = fields.Many2one(
        related='import_wizard_id.picking_id',
        string='Transfer',
    )
    point_id = fields.Many2one(
        related='import_wizard_id.point_id',
        string='Monitoring Point',
    )
    filename = fields.Char(
        related='import_wizard_id.filename',
        string='File',
    )
    logger_id = fields.Many2one(
        related='import_wizard_id.logger_id',
        string='Logger',
    )
    new_count = fields.Integer(
        string='New Readings',
        readonly=True,
        help='Readings of the file at times not recorded yet, imported on confirmation.',
    )
    line_ids = fields.One2many(
        comodel_name='pharma.cold.reading.clash.wizard.line',
        inverse_name='wizard_id',
        string='Clashing Readings',
        readonly=True,
    )
    has_out_of_range = fields.Boolean(
        compute='_compute_has_out_of_range',
        help='True when a skipped temperature is outside the permitted range.',
    )

    @api.depends('line_ids.is_out_of_range')
    def _compute_has_out_of_range(self):
        for wizard in self:
            wizard.has_out_of_range = any(wizard.line_ids.mapped('is_out_of_range'))

    def _clash_summary(self):
        """Return one text line per skipped reading, for the chatter."""
        self.ensure_one()
        lines = []
        for line in self.line_ids:
            local_time = fields.Datetime.context_timestamp(self, line.read_on)
            lines.append(self.env._(
                "• %(time)s: kept %(old).2f °C, skipped %(new).2f °C%(flag)s",
                time=local_time.strftime('%Y-%m-%d %H:%M'),
                old=line.existing_value,
                new=line.new_value,
                flag=self.env._(" (OUT OF RANGE)") if line.is_out_of_range else '',
            ))
        return '\n'.join(lines)

    def _get_qa_reviewer(self):
        """Return the QA manager who reviews skipped out-of-range readings.

        Transit points are created by the operator who uploads the file, so
        their responsible is not a reviewer. A QA manager who is not a system
        administrator is preferred, then any QA manager, then the responsible.
        """
        qa_managers = self.env['res.users'].search([
            ('all_group_ids', 'in', self.env.ref('pharmaceutical_base.group_pharma_qa_manager').id),
            ('company_ids', 'in', self.env.company.id),
            ('share', '=', False),
        ], order='id')
        return (qa_managers.filtered(lambda user: not user._is_system())[:1]
                or qa_managers[:1] or self.point_id.responsible_id)

    def _log_skipped_readings(self):
        """Post the skipped readings and the confirming user on the transfer
        (or the monitoring point) and ask QA to review out-of-range ones."""
        self.ensure_one()
        target = self.picking_id or self.point_id
        message = self.env._(
            "Logger file '%(file)s' imported anyway by %(user)s. %(count)d reading(s) were "
            "skipped because a different temperature was already recorded at the same time "
            "(possible wrong logger file):\n%(lines)s",
            file=self.filename or self.env._('Logger File'),
            user=self.env.user.name,
            count=len(self.line_ids),
            lines=self._clash_summary(),
        )
        target.message_post(body=plaintext2html(message))
        if self.has_out_of_range:
            reviewer = self._get_qa_reviewer()
            if reviewer:
                target.activity_schedule(
                    activity_type_id=self.env.ref('mail.mail_activity_data_todo').id,
                    summary=self.env._("Review skipped out-of-range logger readings"),
                    note=plaintext2html(message),
                    user_id=reviewer.id,
                )

    def action_import_anyway(self):
        """Import the readings at new times, keep the recorded ones and log
        what was skipped."""
        self.ensure_one()
        result = True
        if self.new_count:
            result = self.import_wizard_id.with_context(
                pharma_confirm_reading_clash=True).action_import()
        self._log_skipped_readings()
        return result


class PharmaColdReadingClashWizardLine(models.TransientModel):
    """One reading of the uploaded file clashing with a recorded reading."""
    _name = 'pharma.cold.reading.clash.wizard.line'
    _description = 'Logger File Reading Clash Line'
    _order = 'read_on'

    wizard_id = fields.Many2one(
        comodel_name='pharma.cold.reading.clash.wizard',
        required=True,
        ondelete='cascade',
    )
    read_on = fields.Datetime(string='Reading Time', readonly=True)
    existing_value = fields.Float(
        string='Recorded (°C)', digits=(16, 2), readonly=True,
        help='Temperature already recorded at this time; it is kept.')
    new_value = fields.Float(
        string='In This File (°C)', digits=(16, 2), readonly=True,
        help='Temperature in the uploaded file at this time; it is not imported.')
    is_out_of_range = fields.Boolean(
        string='Out of Range', readonly=True,
        help='The temperature in the file is outside the permitted range.')
