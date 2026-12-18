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
from __future__ import annotations

from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .hr_employee import DOCTOR_DOMAIN


class HospitalOnlineConsultation(models.Model):
    """A remote (video) consultation between a doctor and a patient.

    The video call itself is Odoo Discuss's built-in RTC: scheduling creates a
    private ``discuss.channel`` (type ``group``, default display mode
    ``video_full_screen``) whose public invitation link lets the patient join
    from any browser as a guest - no account or app required. Staff join the
    same channel from inside Odoo.
    """

    _name = 'hospital.online.consultation'
    _description = 'Online Patient Consultation'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'scheduled_datetime desc, id desc'
    _check_company_auto = True

    # === IDENTITY === #
    name = fields.Char(
        string='Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )

    # === PARTICIPANTS === #
    patient_id = fields.Many2one(
        comodel_name='hospital.patient',
        string='Patient',
        required=True,
        tracking=True,
        check_company=True,
        index=True,
    )
    patient_age = fields.Integer(related='patient_id.age', string='Age')
    patient_gender = fields.Selection(related='patient_id.gender', string='Gender')
    invite_email = fields.Char(
        string='Invitation Email',
        compute='_compute_invite_email',
        store=True,
        readonly=False,
        tracking=True,
        help="Where the video-call link is sent. Pre-filled from the patient's "
             "email; change it to send the link somewhere else (e.g. a relative).",
    )
    doctor_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Doctor',
        domain=DOCTOR_DOMAIN,
        required=True,
        tracking=True,
        check_company=True,
        index=True,
    )
    appointment_id = fields.Many2one(
        comodel_name='hospital.appointment',
        string='Appointment',
        check_company=True,
        domain="[('patient_id', '=', patient_id)]",
        help="Optional link to the appointment this online consultation fulfils.",
    )

    # === SCHEDULE === #
    scheduled_datetime = fields.Datetime(
        string='Scheduled At',
        required=True,
        default=fields.Datetime.now,
        tracking=True,
        index=True,
    )
    duration = fields.Float(
        string='Planned Duration',
        default=0.5,
        help="Planned length of the call, in hours.",
    )
    end_datetime = fields.Datetime(
        string='Ends At',
        compute='_compute_end_datetime',
        store=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('scheduled', 'Scheduled'),
            ('in_progress', 'In Progress'),
            ('done', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        copy=False,
        index=True,
    )
    fee = fields.Monetary(
        string='Consultation Fee',
        currency_field='currency_id',
        compute='_compute_fee',
        store=True,
        readonly=False,
    )

    # === VIDEO CALL (Discuss) === #
    channel_id = fields.Many2one(
        comodel_name='discuss.channel',
        string='Discuss Channel',
        readonly=True,
        copy=False,
        ondelete='set null',
    )
    invitation_url = fields.Char(
        string='Patient Join Link',
        compute='_compute_invitation_url',
        help="Public link the patient opens to join the video call as a guest.",
    )
    call_active = fields.Boolean(
        string='Call in Progress',
        compute='_compute_call_status',
        help="True while at least one participant is connected to the video call.",
    )
    participant_count = fields.Integer(
        string='Participants in Call',
        compute='_compute_call_status',
    )
    call_started_at = fields.Datetime(string='Call Started', readonly=True, copy=False)
    call_ended_at = fields.Datetime(string='Call Ended', readonly=True, copy=False)
    actual_duration = fields.Float(
        string='Actual Duration',
        compute='_compute_actual_duration',
        store=True,
        help="Time between starting and ending the consultation, in hours.",
    )

    # === CLINICAL === #
    chief_complaint = fields.Text(string='Chief Complaint')
    consultation_notes = fields.Text(string='Consultation Notes')
    diagnosis = fields.Text(string='Diagnosis')
    advice = fields.Text(string='Advice')
    follow_up_date = fields.Date(string='Follow-up Date')
    prescription_id = fields.Many2one(
        comodel_name='hospital.prescription',
        string='Prescription',
        readonly=True,
        copy=False,
    )
    notes = fields.Text(string='Internal Notes')

    # ------------------------------------------------------------------ #
    # Computes / constraints
    # ------------------------------------------------------------------ #

    @api.depends('patient_id')
    def _compute_invite_email(self):
        """Pre-fill invitation email from patient email."""
        for rec in self:
            if rec.patient_id and not rec.invite_email:
                rec.invite_email = rec.patient_id.email

    @api.depends('doctor_id')
    def _compute_fee(self):
        """Pre-fill consultation fee from doctor consultation fee."""
        for rec in self:
            if rec.doctor_id and not rec.fee:
                rec.fee = rec.doctor_id.consultation_fee

    @api.depends('scheduled_datetime', 'duration')
    def _compute_end_datetime(self):
        """Compute consultation scheduled end time based on planned duration."""
        for rec in self:
            if rec.scheduled_datetime:
                rec.end_datetime = rec.scheduled_datetime + timedelta(hours=rec.duration or 0.0)
            else:
                rec.end_datetime = False

    @api.depends('channel_id.uuid')
    def _compute_invitation_url(self):
        """Generate public guest invitation URL for patient video call."""
        base_url = self.get_base_url()
        for rec in self:
            rec.invitation_url = (
                f"{base_url}{rec.channel_id.invitation_url}" if rec.channel_id else False
            )

    @api.depends('channel_id')
    def _compute_call_status(self):
        """Determine if a video call is active and count active participants."""
        # rtc_session_ids is restricted to base.group_system on the channel,
        # so count sessions with sudo - it's a live-presence indicator only.
        Session = self.env['discuss.channel.rtc.session'].sudo()
        channels = self.channel_id
        counts = {}
        if channels:
            for group in Session._read_group(
                [('channel_id', 'in', channels.ids)], ['channel_id'], ['__count']
            ):
                counts[group[0].id] = group[1]
        for rec in self:
            count = counts.get(rec.channel_id.id, 0) if rec.channel_id else 0
            rec.participant_count = count
            rec.call_active = count > 0

    @api.depends('call_started_at', 'call_ended_at')
    def _compute_actual_duration(self):
        """Calculate actual call duration in hours."""
        for rec in self:
            if rec.call_started_at and rec.call_ended_at:
                delta = rec.call_ended_at - rec.call_started_at
                rec.actual_duration = delta.total_seconds() / 3600.0
            else:
                rec.actual_duration = 0.0

    @api.constrains('duration')
    def _check_duration(self):
        """Ensure planned duration is strictly positive."""
        for rec in self:
            if rec.duration <= 0:
                raise ValidationError(_("The planned duration must be greater than zero."))

    @api.constrains('doctor_id', 'scheduled_datetime', 'duration', 'state')
    def _check_doctor_consultation_overlap(self):
        """Prevent double-booking the same doctor for overlapping online consultations."""
        for rec in self:
            if rec.state == 'cancelled' or not rec.doctor_id or not rec.scheduled_datetime:
                continue
            start_dt = rec.scheduled_datetime
            duration = rec.duration or 0.5
            end_dt = rec.end_datetime or (start_dt + timedelta(hours=duration))
            rec_id = rec._origin.id if rec._origin else (rec.id if isinstance(rec.id, int) else False)
            domain = [
                ('doctor_id', '=', rec.doctor_id.id),
                ('state', '!=', 'cancelled'),
                ('scheduled_datetime', '<', end_dt),
                ('end_datetime', '>', start_dt),
            ]
            if rec_id:
                domain.append(('id', '!=', rec_id))
            conflict = self.search(domain, limit=1)
            if conflict:
                raise ValidationError(_(
                    "Doctor %(doctor)s is already booked for online consultation %(ref)s "
                    "from %(start)s to %(end)s. Overlapping consultations are not allowed.",
                    doctor=rec.doctor_id.name,
                    ref=conflict.name,
                    start=fields.Datetime.to_string(conflict.scheduled_datetime),
                    end=fields.Datetime.to_string(conflict.end_datetime),
                ))

    @api.constrains('patient_id', 'scheduled_datetime', 'duration', 'state')
    def _check_patient_consultation_overlap(self):
        """Prevent booking the same patient for overlapping online consultations."""
        for rec in self:
            if rec.state == 'cancelled' or not rec.patient_id or not rec.scheduled_datetime:
                continue
            start_dt = rec.scheduled_datetime
            duration = rec.duration or 0.5
            end_dt = rec.end_datetime or (start_dt + timedelta(hours=duration))
            rec_id = rec._origin.id if rec._origin else (rec.id if isinstance(rec.id, int) else False)
            domain = [
                ('patient_id', '=', rec.patient_id.id),
                ('state', '!=', 'cancelled'),
                ('scheduled_datetime', '<', end_dt),
                ('end_datetime', '>', start_dt),
            ]
            if rec_id:
                domain.append(('id', '!=', rec_id))
            conflict = self.search(domain, limit=1)
            if conflict:
                raise ValidationError(_(
                    "Patient %(patient)s already has an online consultation (%(ref)s) scheduled "
                    "from %(start)s to %(end)s. Overlapping consultations are not allowed.",
                    patient=rec.patient_id.name,
                    ref=conflict.name,
                    start=fields.Datetime.to_string(conflict.scheduled_datetime),
                    end=fields.Datetime.to_string(conflict.end_datetime),
                ))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_started(self) -> None:
        """Only draft or cancelled consultations may be deleted."""
        if any(rec.state not in ('draft', 'cancelled') for rec in self):
            raise UserError(_(
                "You can only delete draft or cancelled online consultations. "
                "Cancel this one first."
            ))

    # ------------------------------------------------------------------ #
    # CRUD
    # ------------------------------------------------------------------ #

    @api.model_create_multi
    def create(self, vals_list):
        """Assign a sequence-based reference number when none is supplied."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.online.consultation'
                ) or _('New')
        return super().create(vals_list)

    # ------------------------------------------------------------------ #
    # Discuss channel helpers
    # ------------------------------------------------------------------ #

    def _get_staff_partner_ids(self):
        """Internal partners who should be channel members: the doctor's user
        (if any) and whoever is operating the record right now."""
        self.ensure_one()
        partners = self.env.user.partner_id
        if self.doctor_id.user_id:
            partners |= self.doctor_id.user_id.partner_id
        # A patient with a portal login can join from their own account too;
        # everyone else uses the guest invitation link.
        if self.patient_id.partner_id and self.patient_id.partner_id.user_ids:
            partners |= self.patient_id.partner_id
        return partners.ids

    def _channel_name(self):
        """Generate display name for the Discuss video consultation room."""
        self.ensure_one()
        return _("%(ref)s · %(patient)s / %(doctor)s",
                 ref=self.name, patient=self.patient_id.name, doctor=self.doctor_id.name)

    def _ensure_channel(self):
        """Create the private video channel on first use, and make sure the
        current staff members are in it (the doctor may have changed)."""
        self.ensure_one()
        partner_ids = self._get_staff_partner_ids()
        if not self.channel_id:
            # sudo: discuss.channel - group channels are created by the
            # scheduler for participants who may not have channel create rights.
            # Every staff partner has a user (see _get_staff_partner_ids).
            channel = self.env['discuss.channel'].sudo()._create_group(
                users_to=self.env['res.partner'].browse(partner_ids).user_ids,
                default_display_mode='video_full_screen',
                name=self._channel_name(),
            )
            self.channel_id = channel.id
            channel.message_post(
                body=_(
                    "Video consultation room for %(patient)s with %(doctor)s, "
                    "scheduled %(when)s.",
                    patient=self.patient_id.name,
                    doctor=self.doctor_id.name,
                    when=fields.Datetime.context_timestamp(self, self.scheduled_datetime)
                        .strftime('%d %b %Y, %H:%M'),
                ),
                message_type='comment',
                subtype_xmlid='mail.mt_note',
            )
        else:
            channel = self.channel_id.sudo()
            missing = set(partner_ids) - set(channel.channel_member_ids.partner_id.ids)
            if missing:
                channel._add_members(
                    partners=self.env['res.partner'].browse(missing),
                    post_joined_message=False,
                )
        return self.channel_id

    def _discuss_action(self, join_call=True):
        """Client action opening this consultation's channel in Discuss.

        ``active_id`` must be the ``<model>_<id>`` string Discuss parses; it is
        set in both ``params`` and ``context`` so the form button's own
        ``active_id`` (this record's integer id) cannot leak through.
        ``call: accept`` makes Discuss join the video call immediately.
        """
        self.ensure_one()
        params = {'active_id': f'discuss.channel_{self.channel_id.id}'}
        if join_call:
            params['call'] = 'accept'
        return {
            'type': 'ir.actions.client',
            'tag': 'mail.action_discuss',
            'name': _('Video Consultation'),
            'params': params,
            'context': dict(params),
        }

    def _send_invitation(self):
        """Send video consultation invitation email to the patient."""
        template = self.env.ref(
            'medico_hospital_management.mail_template_online_consultation_invitation',
            raise_if_not_found=False,
        )
        for rec in self:
            if not rec.invite_email:
                continue
            if not rec.channel_id:
                rec._ensure_channel()
            if template:
                template.send_mail(rec.id, force_send=True)
            rec.message_post(
                body=_("Video-call invitation sent to %(email)s.", email=rec.invite_email),
                message_type='notification',
                subtype_xmlid='mail.mt_note',
            )

    # ------------------------------------------------------------------ #
    # Workflow actions
    # ------------------------------------------------------------------ #

    def action_schedule(self):
        """Schedule consultation, initialize Discuss channel, and send invite."""
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_("Only draft consultations can be scheduled."))
            rec._ensure_channel()
            rec.state = 'scheduled'
        self._send_invitation()
        return True

    def action_send_invitation(self):
        """Resend video call invitation to the patient email."""
        for rec in self:
            if rec.state in ('done', 'cancelled'):
                raise UserError(_("This consultation is closed; nothing to invite to."))
            if not rec.invite_email:
                raise UserError(_("Set an invitation email first."))
        self._send_invitation()
        return True

    def action_start_call(self):
        """Doctor starts the consultation: mark it live and jump into the call."""
        self.ensure_one()
        if self.state not in ('draft', 'scheduled'):
            raise UserError(_("This consultation is not waiting to be started."))
        self._ensure_channel()
        vals = {'state': 'in_progress'}
        if not self.call_started_at:
            vals['call_started_at'] = fields.Datetime.now()
        self.write(vals)
        if self.appointment_id and self.appointment_id.state in ('draft', 'confirmed'):
            self.appointment_id.action_confirm()
            self.appointment_id.action_in_progress()
        return self._discuss_action(join_call=True)

    def action_join_call(self):
        """Join (or re-join) the video call without changing the workflow state."""
        self.ensure_one()
        if self.state in ('done', 'cancelled'):
            raise UserError(_("This consultation is closed."))
        self._ensure_channel()
        return self._discuss_action(join_call=True)

    def action_open_channel(self):
        """Open the chat room in Discuss without auto-joining the call."""
        self.ensure_one()
        self._ensure_channel()
        return self._discuss_action(join_call=False)

    def action_end_consultation(self):
        """End the consultation call and mark status as done."""
        for rec in self:
            if rec.state != 'in_progress':
                raise UserError(_("Only an in-progress consultation can be ended."))
            rec.write({'state': 'done', 'call_ended_at': fields.Datetime.now()})
            if rec.channel_id:
                rec.channel_id.sudo().message_post(
                    body=_("Consultation ended by %(user)s.", user=self.env.user.name),
                    message_type='comment',
                    subtype_xmlid='mail.mt_note',
                )
            if rec.appointment_id and rec.appointment_id.state == 'in_progress':
                rec.appointment_id.action_done()
        return True

    def action_cancel(self):
        """Cancel the online consultation."""
        for rec in self:
            if rec.state in ('done', 'cancelled'):
                raise UserError(_("This consultation is already closed."))
            rec.state = 'cancelled'
            if rec.channel_id:
                rec.channel_id.sudo().message_post(
                    body=_("This online consultation has been cancelled."),
                    message_type='comment',
                    subtype_xmlid='mail.mt_note',
                )
        return True

    def action_reset_to_draft(self):
        """Reset cancelled consultation to draft status."""
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(_("Only cancelled consultations can be reset to draft."))
            rec.write({'state': 'draft', 'call_started_at': False, 'call_ended_at': False})
        return True

    def action_create_prescription(self):
        """Create a linked medical prescription from online consultation."""
        self.ensure_one()
        if self.prescription_id:
            return self.action_view_prescription()
        if self.state not in ('in_progress', 'done'):
            raise UserError(_("Start the consultation before prescribing."))
        prescription = self.env['hospital.prescription'].create({
            'patient_id': self.patient_id.id,
            'doctor_id': self.doctor_id.id,
            'date': fields.Date.context_today(self),
        })
        self.prescription_id = prescription.id
        self.message_post(
            body=_("Prescription %(name)s created.", name=prescription.display_name),
            message_type='notification',
            subtype_xmlid='mail.mt_note',
        )
        return self.action_view_prescription()

    def action_view_prescription(self):
        """Open the linked prescription."""
        self.ensure_one()
        if not self.prescription_id:
            raise UserError(_("No prescription linked to this consultation."))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Prescription'),
            'res_model': 'hospital.prescription',
            'res_id': self.prescription_id.id,
            'views': [(False, 'form')],
            'target': 'current',
        }
