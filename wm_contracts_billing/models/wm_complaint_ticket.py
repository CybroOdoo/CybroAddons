from datetime import timedelta

from odoo import api, fields, models


class WmPortalServiceRequestComplaint(models.Model):
    _inherit = 'wm.portal.service.request'

    is_complaint = fields.Boolean(string='Is Complaint', default=False, index=True)
    complaint_category = fields.Selection([
        ('missed_pickup', 'Missed Pickup'),
        ('spillage', 'Spillage / Litter'),
        ('damaged_bin', 'Damaged Bin'),
        ('driver_behavior', 'Driver Behavior'),
        ('billing', 'Billing Dispute'),
        ('other', 'Other'),
    ], string='Complaint Category')
    severity = fields.Selection([
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ], string='Severity', default='medium', tracking=True)
    assigned_user_id = fields.Many2one(
        'res.users',
        string='Assigned To',
        tracking=True,
    )
    sla_id = fields.Many2one(
        'wm.sla',
        string='SLA Policy',
        compute='_compute_sla_id',
        store=True,
        readonly=False,
    )
    response_deadline = fields.Datetime(
        string='Response Deadline',
        compute='_compute_sla_deadlines',
        store=True,
    )
    resolution_deadline = fields.Datetime(
        string='Resolution Deadline',
        compute='_compute_sla_deadlines',
        store=True,
    )
    first_response_date = fields.Datetime(string='First Response At', readonly=True, copy=False)
    resolution_date = fields.Datetime(string='Resolved At', readonly=True, copy=False)
    resolution_notes = fields.Text(string='Resolution Notes')
    sla_status = fields.Selection([
        ('on_track', 'On Track'),
        ('at_risk', 'At Risk'),
        ('breached', 'Breached'),
        ('met', 'Met'),
    ], string='SLA Status', compute='_compute_sla_status')

    @api.depends('contract_id', 'contract_id.sla_id')
    def _compute_sla_id(self):
        for rec in self:
            if rec.contract_id and rec.contract_id.sla_id:
                rec.sla_id = rec.contract_id.sla_id
            elif not rec.sla_id:
                rec.sla_id = False

    @api.depends('is_complaint', 'create_date', 'sla_id', 'sla_id.sla_line_ids')
    def _compute_sla_deadlines(self):
        for rec in self:
            if not rec.is_complaint:
                rec.response_deadline = False
                rec.resolution_deadline = False
                continue
            base_dt = rec.create_date or fields.Datetime.now()
            resp_hours = 24.0
            res_hours = 72.0
            if rec.sla_id:
                for line in rec.sla_id.sla_line_ids:
                    hours = line.target_value * 24.0 if line.target_uom == 'days' else line.target_value
                    if line.metric_type == 'response_time' and hours > 0:
                        resp_hours = hours
                    elif line.metric_type == 'resolution_time' and hours > 0:
                        res_hours = hours
            rec.response_deadline = base_dt + timedelta(hours=resp_hours)
            rec.resolution_deadline = base_dt + timedelta(hours=res_hours)

    @api.depends(
        'is_complaint', 'state', 'response_deadline', 'resolution_deadline',
        'first_response_date', 'resolution_date',
    )
    def _compute_sla_status(self):
        now = fields.Datetime.now()
        for rec in self:
            if not rec.is_complaint:
                rec.sla_status = False
                continue
            if rec.state in ('completed', 'cancelled', 'rejected'):
                if rec.resolution_deadline and rec.resolution_date and rec.resolution_date > rec.resolution_deadline:
                    rec.sla_status = 'breached'
                else:
                    rec.sla_status = 'met'
                continue

            if (rec.response_deadline and not rec.first_response_date and now > rec.response_deadline) or (
                rec.resolution_deadline and now > rec.resolution_deadline
            ):
                rec.sla_status = 'breached'
            elif rec.resolution_deadline and (rec.resolution_deadline - now) <= timedelta(hours=4):
                rec.sla_status = 'at_risk'
            else:
                rec.sla_status = 'on_track'

    def action_mark_responded(self):
        """Record first response timestamp for SLA tracking and move to In Progress."""
        now = fields.Datetime.now()
        for rec in self:
            if not rec.first_response_date:
                rec.first_response_date = now
                if rec.state in ('submitted', 'approved'):
                    rec.state = 'in_progress'
                rec.message_post(body=self.env._("First response recorded for SLA tracking."))

    def action_complete(self):
        res = super().action_complete()
        now = fields.Datetime.now()
        for rec in self:
            if rec.is_complaint and not rec.resolution_date:
                rec.resolution_date = now
        return res

    @api.model
    def _cron_check_complaint_sla(self):
        """Post SLA breach warnings on open complaint tickets."""
        now = fields.Datetime.now()
        breached = self.search([
            ('is_complaint', '=', True),
            ('state', 'not in', ('completed', 'cancelled', 'rejected')),
            '|',
            '&', ('first_response_date', '=', False), ('response_deadline', '<', now),
            ('resolution_deadline', '<', now),
        ])
        for ticket in breached:
            ticket.message_post(
                body=self.env._(
                    "SLA Breach Alert: Complaint %(name)s has exceeded its target deadline.",
                    name=ticket.name or ticket.id,
                )
            )
