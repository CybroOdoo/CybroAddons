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

from datetime import datetime, timedelta

from odoo.addons.mail.tests.common import MockEmail
from odoo.exceptions import UserError, ValidationError

from .common import HospitalTestCommon


class TestHospitalOnlineConsultation(HospitalTestCommon, MockEmail):
    """Video consultation: scheduling, Discuss channel, invitation mail,
    call workflow, appointment sync and prescriptions."""

    def _create_consultation(self, **vals):
        values = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'scheduled_datetime': datetime(2030, 1, 15, 10, 0),
            'duration': 0.5,
        }
        values.update(vals)
        return self.env['hospital.online.consultation'].create(values)

    def _invitation_mails(self, consultation):
        return self._new_mails.filtered(
            lambda m: m.model == consultation._name and m.res_id == consultation.id
        )

    def test_defaults_and_computes(self) -> None:
        consultation = self._create_consultation(duration=1.5)
        self.assertTrue(consultation.name.startswith('OCON/'))
        self.assertEqual(consultation.state, 'draft')
        self.assertEqual(consultation.invite_email, 'alice.hms@example.com')
        self.assertEqual(consultation.fee, 500.0)
        self.assertEqual(consultation.end_datetime, datetime(2030, 1, 15, 11, 30))
        self.assertFalse(consultation.invitation_url)
        self.assertFalse(consultation.call_active)

    def test_explicit_fee_and_email_kept(self) -> None:
        consultation = self._create_consultation(fee=42.0, invite_email='relative@example.com')
        self.assertEqual(consultation.fee, 42.0)
        self.assertEqual(consultation.invite_email, 'relative@example.com')

    def test_duration_must_be_positive(self) -> None:
        with self.assertRaisesRegex(ValidationError, "greater than zero"):
            self._create_consultation(duration=0.0)

    def test_schedule_creates_channel_and_sends_invitation(self) -> None:
        consultation = self._create_consultation(chief_complaint='Rash')
        with self.mock_mail_gateway():
            consultation.with_user(self.user_doctor).action_schedule()
        self.assertEqual(consultation.state, 'scheduled')
        channel = consultation.channel_id
        self.assertTrue(channel)
        self.assertEqual(channel.channel_type, 'group')
        self.assertEqual(channel.default_display_mode, 'video_full_screen')
        self.assertIn(self.user_doctor.partner_id, channel.channel_member_ids.partner_id)
        self.assertTrue(consultation.invitation_url.endswith(channel.invitation_url))

        mails = self._invitation_mails(consultation)
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails.email_to, 'alice.hms@example.com')
        self.assertIn(consultation.name, mails.subject)
        self.assertIn(self.doctor.name, mails.subject)
        self.assertIn(channel.invitation_url, mails.body_html)
        self.assertIn('Rash', mails.body_html)
        self.assertTrue(consultation.message_ids.filtered(
            lambda m: 'invitation sent to alice.hms@example.com' in (m.body or '')
        ))

    def test_schedule_without_email_skips_mail(self) -> None:
        consultation = self._create_consultation(patient_id=self.patient_2.id)
        self.assertFalse(consultation.invite_email)
        with self.mock_mail_gateway():
            consultation.action_schedule()
        self.assertEqual(consultation.state, 'scheduled')
        self.assertTrue(consultation.channel_id)
        self.assertFalse(self._invitation_mails(consultation))

    def test_schedule_only_from_draft(self) -> None:
        consultation = self._create_consultation()
        consultation.action_schedule()
        with self.assertRaisesRegex(UserError, "Only draft"):
            consultation.action_schedule()

    def test_resend_invitation_rules(self) -> None:
        no_mail = self._create_consultation(patient_id=self.patient_2.id)
        with self.assertRaisesRegex(UserError, "invitation email"):
            no_mail.action_send_invitation()
        consultation = self._create_consultation(scheduled_datetime=datetime(2030, 1, 15, 11, 0))
        with self.mock_mail_gateway():
            consultation.action_send_invitation()
        self.assertEqual(len(self._invitation_mails(consultation)), 1)
        self.assertTrue(consultation.channel_id, "resending creates the room if needed")
        consultation.action_cancel()
        with self.assertRaisesRegex(UserError, "closed"):
            consultation.action_send_invitation()

    def test_start_call_and_end(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        consultation = self._create_consultation(appointment_id=appt.id)
        consultation.action_schedule()
        action = consultation.action_start_call()
        self.assertEqual(consultation.state, 'in_progress')
        self.assertTrue(consultation.call_started_at)
        self.assertEqual(appt.state, 'in_progress')
        self.assertEqual(action['tag'], 'mail.action_discuss')
        self.assertEqual(action['params']['active_id'], f'discuss.channel_{consultation.channel_id.id}')
        self.assertEqual(action['params']['call'], 'accept')

        consultation.action_end_consultation()
        self.assertEqual(consultation.state, 'done')
        self.assertTrue(consultation.call_ended_at)
        self.assertGreaterEqual(consultation.actual_duration, 0.0)
        self.assertEqual(appt.state, 'done')

    def test_start_call_moves_draft_appointment_forward(self) -> None:
        """action_start_call advances a draft *or* confirmed appointment."""
        appt = self._create_appointment()
        consultation = self._create_consultation(appointment_id=appt.id)
        consultation.action_start_call()
        self.assertEqual(appt.state, 'in_progress')

    def test_start_call_state_guard(self) -> None:
        consultation = self._create_consultation()
        consultation.action_start_call()
        with self.assertRaisesRegex(UserError, "not waiting"):
            consultation.action_start_call()

    def test_join_and_open_channel(self) -> None:
        consultation = self._create_consultation()
        join = consultation.action_join_call()
        self.assertEqual(consultation.state, 'draft', "joining does not change the workflow")
        self.assertEqual(join['params']['call'], 'accept')
        open_action = consultation.action_open_channel()
        self.assertNotIn('call', open_action['params'])
        self.assertEqual(len(consultation.channel_id), 1)

    def test_doctor_change_adds_member(self) -> None:
        consultation = self._create_consultation()
        consultation.action_open_channel()
        consultation.doctor_id = self.doctor_2
        consultation.action_open_channel()
        self.assertIn(self.user_doctor_2.partner_id, consultation.channel_id.channel_member_ids.partner_id)

    def test_end_requires_in_progress(self) -> None:
        consultation = self._create_consultation()
        with self.assertRaisesRegex(UserError, "in-progress"):
            consultation.action_end_consultation()

    def test_actual_duration(self) -> None:
        start = datetime(2030, 1, 1, 9, 0)
        consultation = self._create_consultation()
        consultation.write({'call_started_at': start, 'call_ended_at': start + timedelta(minutes=45)})
        self.assertAlmostEqual(consultation.actual_duration, 0.75)

    def test_cancel_and_reset(self) -> None:
        consultation = self._create_consultation()
        consultation.action_start_call()
        with self.assertRaisesRegex(UserError, "Only cancelled"):
            consultation.action_reset_to_draft()
        consultation.action_cancel()
        self.assertEqual(consultation.state, 'cancelled')
        with self.assertRaisesRegex(UserError, "already closed"):
            consultation.action_cancel()
        with self.assertRaisesRegex(UserError, "closed"):
            consultation.action_join_call()
        consultation.action_reset_to_draft()
        self.assertEqual(consultation.state, 'draft')
        self.assertFalse(consultation.call_started_at)

    def test_create_prescription(self) -> None:
        consultation = self._create_consultation()
        with self.assertRaisesRegex(UserError, "Start the consultation"):
            consultation.action_create_prescription()
        with self.assertRaisesRegex(UserError, "No prescription"):
            consultation.action_view_prescription()
        consultation.action_start_call()
        action = consultation.action_create_prescription()
        rx = consultation.prescription_id
        self.assertEqual(action['res_id'], rx.id)
        self.assertEqual(rx.patient_id, self.patient)
        self.assertEqual(rx.doctor_id, self.doctor)
        self.assertEqual(rx.state, 'draft')
        again = consultation.action_create_prescription()
        self.assertEqual(again['res_id'], rx.id, "a second click reopens the same prescription")

    def test_unlink_guard(self) -> None:
        consultation = self._create_consultation()
        consultation.action_schedule()
        with self.assertRaisesRegex(UserError, "draft or cancelled"):
            consultation.unlink()
        consultation.action_cancel()
        consultation.unlink()
        self.assertFalse(consultation.exists())

    def test_doctor_consultation_overlap_prevented(self) -> None:
        start = datetime(2030, 2, 1, 10, 0)
        # First consultation: 10:00 to 10:30 with doctor
        self._create_consultation(
            doctor_id=self.doctor.id,
            patient_id=self.patient.id,
            scheduled_datetime=start,
            duration=0.5,
        )
        # Attempt exact same slot
        with self.assertRaisesRegex(ValidationError, "already booked"):
            self._create_consultation(
                doctor_id=self.doctor.id,
                patient_id=self.patient_2.id,
                scheduled_datetime=start,
                duration=0.5,
            )
        # Attempt overlapping slot (10:15 to 10:45)
        with self.assertRaisesRegex(ValidationError, "already booked"):
            self._create_consultation(
                doctor_id=self.doctor.id,
                patient_id=self.patient_2.id,
                scheduled_datetime=start + timedelta(minutes=15),
                duration=0.5,
            )
        # Back-to-back slot (10:30 to 11:00) is allowed
        con2 = self._create_consultation(
            doctor_id=self.doctor.id,
            patient_id=self.patient_2.id,
            scheduled_datetime=start + timedelta(minutes=30),
            duration=0.5,
        )
        self.assertTrue(con2)
        # Different doctor at 10:00 with patient 2 is allowed
        con3 = self._create_consultation(
            doctor_id=self.doctor_2.id,
            patient_id=self.patient_2.id,
            scheduled_datetime=start,
            duration=0.5,
        )
        self.assertTrue(con3)

    def test_patient_consultation_overlap_prevented(self) -> None:
        start = datetime(2030, 2, 2, 14, 0)
        self._create_consultation(
            doctor_id=self.doctor.id,
            patient_id=self.patient.id,
            scheduled_datetime=start,
            duration=0.5,
        )
        # Same patient cannot be booked with another doctor at the same time
        with self.assertRaisesRegex(ValidationError, "already has an online consultation"):
            self._create_consultation(
                doctor_id=self.doctor_2.id,
                patient_id=self.patient.id,
                scheduled_datetime=start,
                duration=0.5,
            )
