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

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form
from odoo.tools import mute_logger

from .common import HospitalTestCommon


class HospitalInvoicingCommon(HospitalTestCommon):

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.tax_10 = cls.env['account.tax'].create({
            'name': 'HMS Tax 10%',
            'amount_type': 'percent',
            'amount': 10.0,
            'type_tax_use': 'sale',
            'company_id': cls.company.id,
            'country_id': (cls.company.account_fiscal_country_id or cls.env.ref('base.us')).id,
        })

    def _pay(self, invoices, user=None):
        """Register the full payment of ``invoices`` through the native wizard."""
        Register = self.env['account.payment.register']
        if user:
            Register = Register.with_user(user)
        Register.with_context(
            active_model='account.move', active_ids=invoices.ids,
        ).create({}).action_create_payments()

    def _insured_invoice(self, pct=70.0, lines=None, **vals):
        return self._create_invoice(
            lines=lines,
            hospital_insurance_company_id=self.insurer.id,
            hospital_insurance_policy_no='POL-HMS-1',
            hospital_insurance_coverage_pct=pct,
            **vals,
        )


class TestHospitalInvoiceFromSources(HospitalInvoicingCommon):
    """action_create_invoice / action_view_invoices on every source document."""

    def _invoice_from(self, record):
        action = record.action_create_invoice()
        self.assertEqual(action['res_model'], 'account.move')
        invoice = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(invoice.move_type, 'out_invoice')
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(invoice.partner_id, record.patient_id.partner_id)
        self.assertEqual(invoice.hospital_patient_id, record.patient_id)
        self.assertEqual(invoice.company_id, record.company_id)
        self.assertEqual(invoice.hospital_invoice_role, 'patient')
        self.assertTrue(invoice._hospital_is_hospital())
        self.assertEqual(record.invoice_count, 1)
        self.assertEqual(record.invoice_ids, invoice)
        return invoice

    def _assert_view_action(self, record, field: str, billing_type: str) -> None:
        action = record.action_view_invoices()
        self.assertEqual(action['res_model'], 'account.move')
        self.assertEqual(action['domain'], [(field, '=', record.id)])
        self.assertEqual(action['context']['default_move_type'], 'out_invoice')
        self.assertEqual(action['context']['default_hospital_billing_type'], billing_type)
        self.assertEqual(action['context'][f'default_{field}'], record.id)
        self.assertEqual(action['context']['default_hospital_patient_id'], record.patient_id.id)

    def test_appointment_invoice_charges_consultation_fee(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        appt.action_create_opd()
        invoice = self._invoice_from(appt)
        self.assertEqual(invoice.hospital_billing_type, 'opd')
        self.assertEqual(invoice.hospital_appointment_id, appt)
        self.assertEqual(invoice.hospital_opd_id, appt.opd_id)
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        self.assertIn(self.doctor.name, invoice.invoice_line_ids.name)
        self.assertEqual(invoice.invoice_line_ids.quantity, 1.0)
        self.assertEqual(invoice.amount_untaxed, 500.0)
        self._assert_view_action(appt, 'hospital_appointment_id', 'opd')

    def test_opd_invoice_links_appointment(self) -> None:
        appt = self._create_appointment()
        opd = self._create_opd(appointment_id=appt.id, doctor_id=self.doctor_2.id)
        invoice = self._invoice_from(opd)
        self.assertEqual(invoice.hospital_billing_type, 'opd')
        self.assertEqual(invoice.hospital_opd_id, opd)
        self.assertEqual(invoice.hospital_appointment_id, appt)
        self.assertEqual(invoice.amount_untaxed, self.doctor_2.consultation_fee)
        self.assertEqual(appt.invoice_count, 1, "the appointment sees the OPD invoice too")
        self._assert_view_action(opd, 'hospital_opd_id', 'opd')

    def test_ipd_invoice(self) -> None:
        ipd = self._create_ipd()
        invoice = self._invoice_from(ipd)
        self.assertEqual(invoice.hospital_billing_type, 'ipd')
        self.assertEqual(invoice.hospital_ipd_id, ipd)
        self.assertFalse(invoice.invoice_line_ids, "IPD charges are entered on the draft invoice")
        self._assert_view_action(ipd, 'hospital_ipd_id', 'ipd')

    def test_lab_invoice_one_line_per_result(self) -> None:
        opd = self._create_opd()
        request = self._create_lab_request(test_types=self.test_cbc | self.test_glucose, opd_id=opd.id)
        request.action_collect_sample()
        invoice = self._invoice_from(request)
        self.assertEqual(invoice.hospital_billing_type, 'lab')
        self.assertEqual(invoice.hospital_lab_request_id, request)
        self.assertEqual(invoice.hospital_opd_id, opd)
        self.assertEqual(
            sorted(invoice.invoice_line_ids.mapped(lambda l: (l.name, l.price_unit))),
            [('HMS Fasting Glucose', 150.0), ('HMS WBC Count', 300.0)],
        )
        self.assertEqual(invoice.amount_untaxed, 450.0)
        self._assert_view_action(request, 'hospital_lab_request_id', 'lab')

    def test_prescription_invoice_prices_from_product(self) -> None:
        ipd = self._create_ipd()
        rx = self._create_prescription(lines=[(self.medicine, 2.0), (self.medicine_2, 3.0)], ipd_id=ipd.id)
        invoice = self._invoice_from(rx)
        self.assertEqual(invoice.hospital_billing_type, 'pharmacy')
        self.assertEqual(invoice.hospital_prescription_id, rx)
        self.assertEqual(invoice.hospital_ipd_id, ipd)
        self.assertEqual(
            sorted(invoice.invoice_line_ids.mapped(lambda l: (l.product_id, l.quantity, l.price_unit)),
                   key=lambda t: t[2]),
            [(self.medicine, 2.0, 25.0), (self.medicine_2, 3.0, 40.0)],
        )
        self.assertEqual(invoice.amount_untaxed, 2 * 25.0 + 3 * 40.0)
        self._assert_view_action(rx, 'hospital_prescription_id', 'pharmacy')

    def test_invoice_count_visible_to_clinical_staff(self) -> None:
        """Doctors have no accounting rights but their boards show the count."""
        opd = self._create_opd()
        opd.action_create_invoice()
        self.assertEqual(opd.with_user(self.user_doctor).invoice_count, 1)


class TestHospitalInvoiceInsurance(HospitalInvoicingCommon):
    """Insurer pre-fill, coverage bounds and the patient/insurer split on posting."""

    def test_selecting_insurer_prefills_coverage(self) -> None:
        Move = self.env['account.move'].with_user(self.user_billing).with_context(
            default_move_type='out_invoice', default_hospital_billing_type='opd',
        )
        with Form(Move) as form:
            form.hospital_patient_id = self.patient
            self.assertEqual(form.partner_id, self.patient.partner_id)
            form.hospital_insurance_company_id = self.insurer
            self.assertEqual(form.hospital_insurance_coverage_pct, 70.0)
            with form.invoice_line_ids.new() as line:
                line.name = 'Consultation'
                line.price_unit = 100.0
        self.assertEqual(form.record.hospital_invoice_role, 'patient')

    def test_coverage_must_be_between_0_and_100(self) -> None:
        invoice = self._create_invoice()
        for pct in (0.0, 100.0):
            invoice.hospital_insurance_coverage_pct = pct
            invoice.flush_recordset()
        for pct in (-1.0, 100.5):
            with self.subTest(pct=pct), self.assertRaises(IntegrityError), \
                    mute_logger('odoo.sql_db'), self.env.cr.savepoint():
                invoice.hospital_insurance_coverage_pct = pct
                invoice.flush_recordset()

    def test_non_hospital_invoice_has_no_role(self) -> None:
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.patient.partner_id.id,
        })
        self.assertFalse(invoice.hospital_invoice_role)
        self.assertFalse(invoice._hospital_is_hospital())

    def test_split_on_post(self) -> None:
        opd = self._create_opd()
        invoice = self._insured_invoice(
            lines=[('Surgery', 1.0, 1000.0), ('Dressing', 2.0, 200.0)],
            hospital_opd_id=opd.id,
        )
        invoice.invoice_line_ids.tax_ids = self.tax_10
        original_total = invoice.amount_total
        self.assertAlmostEqual(original_total, 1540.0)
        self.insurer.partner_id = False

        invoice.action_post()

        insurer_invoice = invoice.hospital_split_move_id
        self.assertTrue(insurer_invoice)
        self.assertEqual(insurer_invoice.hospital_split_move_id, invoice)
        self.assertEqual((invoice.state, insurer_invoice.state), ('posted', 'posted'))
        self.assertEqual(invoice.hospital_invoice_role, 'patient')
        self.assertEqual(insurer_invoice.hospital_invoice_role, 'insurer')
        self.assertEqual(insurer_invoice.move_type, 'out_invoice')
        # The insurer got its own standalone contact on the fly (Odoo 20
        # derives is_company from the VAT, which insurers don't record).
        self.assertTrue(self.insurer.partner_id)
        self.assertEqual(self.insurer.partner_id.commercial_partner_id, self.insurer.partner_id)
        self.assertEqual(insurer_invoice.partner_id, self.insurer.partner_id)
        self.assertEqual(insurer_invoice.ref, invoice.name)
        for fname in ('hospital_patient_id', 'hospital_billing_type', 'hospital_opd_id',
                      'hospital_insurance_company_id', 'hospital_insurance_policy_no',
                      'hospital_insurance_coverage_pct', 'company_id', 'currency_id', 'journal_id'):
            self.assertEqual(insurer_invoice[fname], invoice[fname], fname)

        self.assertEqual(
            sorted(invoice.invoice_line_ids.mapped('price_unit')), [60.0, 300.0])
        self.assertEqual(
            sorted(insurer_invoice.invoice_line_ids.mapped('price_unit')), [140.0, 700.0])
        self.assertEqual(insurer_invoice.invoice_line_ids.tax_ids, self.tax_10)
        self.assertEqual(sorted(insurer_invoice.invoice_line_ids.mapped('quantity')), [1.0, 2.0])
        self.assertIn('Surgery (insurance 70%)', insurer_invoice.invoice_line_ids.mapped('name'))
        self.assertAlmostEqual(invoice.amount_total, 462.0)
        self.assertAlmostEqual(insurer_invoice.amount_total, 1078.0)
        self.assertAlmostEqual(invoice.amount_total + insurer_invoice.amount_total, original_total)
        self.assertAlmostEqual(invoice.hospital_insurance_amount, 1078.0)
        self.assertAlmostEqual(insurer_invoice.hospital_insurance_amount, 1078.0)
        self.assertEqual(opd.invoice_ids, invoice | insurer_invoice)

    def test_insurer_created_with_partner(self) -> None:
        insurer = self.env['hospital.insurance.company'].create({
            'name': 'HMS Partnered Insurer', 'email': 'claims@hms-ins.example.com',
        })
        self.assertEqual(insurer.partner_id.name, 'HMS Partnered Insurer')
        self.assertEqual(insurer.partner_id.email, 'claims@hms-ins.example.com')
        self.assertEqual(insurer.partner_id.commercial_partner_id, insurer.partner_id)

    def test_full_coverage(self) -> None:
        invoice = self._insured_invoice(pct=100.0, lines=[('Surgery', 1.0, 1000.0)])
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(invoice.invoice_line_ids.price_unit, 0.0)
        self.assertAlmostEqual(invoice.amount_total, 0.0)
        self.assertEqual(invoice.payment_state, 'paid', "nothing is left for the patient to pay")
        self.assertAlmostEqual(invoice.hospital_split_move_id.amount_total, 1000.0)

    def test_no_split_without_insurer_or_coverage(self) -> None:
        plain = self._create_invoice()
        zero = self._insured_invoice(pct=0.0)
        (plain | zero).action_post()
        for invoice in (plain, zero):
            self.assertEqual(invoice.state, 'posted')
            self.assertFalse(invoice.hospital_split_move_id)
            self.assertAlmostEqual(invoice.amount_total, 500.0)
            self.assertEqual(invoice.hospital_insurance_amount, 0.0)

    def test_split_invoice_cannot_be_reset_to_draft(self) -> None:
        invoice = self._insured_invoice()
        invoice.action_post()
        insurer_invoice = invoice.hospital_split_move_id
        for move in (invoice, insurer_invoice):
            with self.subTest(role=move.hospital_invoice_role), \
                    self.assertRaisesRegex(UserError, "cannot be reset to draft"):
                move.button_draft()
        # Cancelling one share cancels the whole visit.
        insurer_invoice.button_cancel()
        self.assertEqual((invoice.state, insurer_invoice.state), ('cancel', 'cancel'))
        with self.assertRaisesRegex(UserError, "cannot be reset to draft"):
            invoice.button_draft()

    def test_plain_invoice_can_be_reset_to_draft(self) -> None:
        invoice = self._create_invoice()
        invoice.action_post()
        invoice.button_draft()
        self.assertEqual(invoice.state, 'draft')

    def test_insurer_in_use_cannot_be_deleted(self) -> None:
        self._insured_invoice()
        with self.assertRaisesRegex(UserError, "used on hospital invoices"):
            self.insurer.unlink()
        unused = self.env['hospital.insurance.company'].create({'name': 'HMS Unused Insurer'})
        self.assertEqual(unused.coverage_percentage, 80.0)
        unused.unlink()
        self.assertFalse(unused.exists())


class TestHospitalInvoiceAccess(HospitalInvoicingCommon):
    """Billing officers invoice and collect; clinical roles cannot."""

    def test_billing_officer_creates_posts_and_collects(self) -> None:
        opd = self._create_opd()
        opd.action_start()
        action = opd.with_user(self.user_billing).action_create_invoice()
        invoice = self.env['account.move'].with_user(self.user_billing).browse(action['res_id'])
        invoice.write({
            'hospital_insurance_company_id': self.insurer.id,
            'hospital_insurance_coverage_pct': 50.0,
        })
        self.insurer.partner_id = False
        invoice.action_post()
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(invoice.hospital_split_move_id.state, 'posted')
        self.assertAlmostEqual(invoice.amount_total, 250.0)
        self._pay(invoice, user=self.user_billing)
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))

    def test_clinical_roles_cannot_create_invoices(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        appt.action_create_opd()
        opd = appt.opd_id
        rx = self._create_prescription(opd_id=opd.id)
        rx.action_confirm()
        for user, record in (
            (self.user_doctor, opd),
            (self.user_doctor, appt),
            (self.user_doctor, rx),
            (self.user_nurse, rx),
            (self.user_receptionist, appt),
        ):
            with self.subTest(user=user.login, model=record._name), self.assertRaises(AccessError):
                record.with_user(user).action_create_invoice()
        for user in (self.user_doctor, self.user_nurse):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.env['account.move'].with_user(user).create({
                    'move_type': 'out_invoice',
                    'partner_id': self.patient.partner_id.id,
                    'hospital_billing_type': 'opd',
                })

    def test_concurrent_or_repeated_action_post(self) -> None:
        """When two billing officers confirm the same invoice concurrently,
        or when action_post is called on an already posted invoice, it must
        return False gracefully without raising UserError or a server error."""
        invoice = self._create_invoice()
        self.assertEqual(invoice.state, 'draft')
        # First confirmation by billing officer 1
        invoice.with_user(self.user_billing).action_post()
        self.assertEqual(invoice.state, 'posted')
        # Second confirmation by billing officer 2 on the same invoice
        res2 = invoice.with_user(self.user_billing).action_post()
        self.assertFalse(res2)
        self.assertEqual(invoice.state, 'posted')

    def test_concurrent_action_post_insured(self) -> None:
        """Repeated action_post on an insured invoice does not duplicate insurer split invoice."""
        invoice = self._insured_invoice(pct=50.0)
        self.assertEqual(invoice.state, 'draft')
        invoice.with_user(self.user_billing).action_post()
        self.assertEqual(invoice.state, 'posted')
        split1 = invoice.hospital_split_move_id
        self.assertTrue(split1)
        # Concurrent / repeated post
        res2 = invoice.with_user(self.user_billing).action_post()
        self.assertFalse(res2)
        self.assertEqual(invoice.hospital_split_move_id, split1)


class TestHospitalInvoiceReporting(HospitalInvoicingCommon):
    """Status buckets in the billing report and the board statistics."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.inv_draft = cls._create_invoice(lines=[('Draft fee', 1.0, 100.0)])
        cls.inv_unpaid = cls._create_invoice(lines=[('Unpaid fee', 1.0, 200.0)])
        cls.inv_paid = cls._create_invoice(lines=[('Paid fee', 1.0, 300.0)])
        cls.inv_cancelled = cls._create_invoice(lines=[('Cancelled fee', 1.0, 400.0)])
        cls.inv_insured = cls._create_invoice(
            lines=[('Insured fee', 1.0, 1000.0)],
            hospital_billing_type='lab',
            hospital_insurance_company_id=cls.insurer.id,
            hospital_insurance_coverage_pct=60.0,
        )
        (cls.inv_unpaid | cls.inv_paid | cls.inv_cancelled | cls.inv_insured).action_post()
        cls.inv_insurer = cls.inv_insured.hospital_split_move_id
        cls.inv_cancelled.button_cancel()
        cls.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=cls.inv_paid.ids,
        ).create({}).action_create_payments()

    def _report_data(self, **filters):
        """The billing report over this fixture, every drill level expanded."""
        return self.env['hospital.report'].with_user(self.user_manager).get_print_data(
            'billing',
            {'date_from': self.today, 'date_to': self.today,
             'patient': self.patient.name, **filters},
        )

    def _invoice_rows(self, **filters) -> dict:
        """The record rows of that report, keyed by invoice number."""
        return {
            row['label']: row['values']
            for row in self._report_data(**filters)['rows'] if not row['is_group']
        }

    def test_report_excludes_drafts_by_default(self) -> None:
        data = self._report_data()
        self.assertEqual(
            [column['label'] for column in data['columns']],
            ['Description', 'Date', 'Patient', 'Insurance Company', 'Status',
             'Count', 'Total', 'Amount Due'],
        )
        rows = {
            row['label']: row['values'] for row in data['rows'] if not row['is_group']
        }
        expected = self.inv_unpaid | self.inv_paid | self.inv_cancelled | self.inv_insured | self.inv_insurer
        self.assertEqual(set(rows), set(expected.mapped('name')))
        self.assertEqual(rows[self.inv_unpaid.name]['status'], 'Unpaid')
        self.assertEqual(rows[self.inv_paid.name]['status'], 'Paid')
        self.assertEqual(rows[self.inv_cancelled.name]['status'], 'Cancelled')
        self.assertEqual(rows[self.inv_unpaid.name]['insurance'], 'N/A')
        self.assertEqual(rows[self.inv_insurer.name]['insurance'], self.insurer.name)
        self.assertEqual(rows[self.inv_paid.name]['amount_due'], 0.0)
        self.assertEqual(rows[self.inv_unpaid.name]['amount_total'], 200.0)
        self.assertEqual(rows[self.inv_unpaid.name]['amount_due'], 200.0)
        self.assertEqual(data['totals']['count'], len(expected))
        self.assertAlmostEqual(
            data['totals']['amount_total'], sum(expected.mapped('amount_total_signed')),
        )
        self.assertAlmostEqual(
            data['totals']['amount_due'], sum(expected.mapped('amount_residual_signed')),
        )

    def test_report_drills_billing_type_then_month(self) -> None:
        """The top level is the billing type, the one below it the month."""
        data = self._report_data()
        groups = [row for row in data['rows'] if row['is_group']]
        self.assertEqual({row['value'] for row in groups if row['level'] == 0}, {'opd', 'lab'})
        self.assertEqual(
            {row['value'] for row in groups if row['level'] == 1},
            {str(self.today.replace(day=1))},
        )

    def test_report_status_filter(self) -> None:
        for bucket, expected in (
            ('draft', self.inv_draft),
            ('unpaid', self.inv_unpaid | self.inv_insured | self.inv_insurer),
            ('paid', self.inv_paid),
            ('cancelled', self.inv_cancelled),
        ):
            with self.subTest(bucket=bucket):
                rows = self._invoice_rows(billing_state=bucket)
                self.assertEqual(set(rows), set(expected.mapped('name')))

    def test_report_insurer_filter(self) -> None:
        domain = self.env['hospital.report']._build_domain('billing', {
            'date_from': self.today, 'date_to': self.today,
            'insurance_company_id': self.insurer.id,
        })
        self.assertIn(('hospital_insurance_company_id', '=', self.insurer.id), domain)
        rows = self._invoice_rows(insurance_company_id=self.insurer.id)
        self.assertEqual(set(rows), {self.inv_insured.name, self.inv_insurer.name})

    def test_board_stats(self) -> None:
        ours = (self.inv_draft | self.inv_unpaid | self.inv_paid | self.inv_cancelled
                | self.inv_insured | self.inv_insurer)
        stats = self.env['account.move'].with_user(self.user_billing).hospital_board_stats(
            [('id', 'in', ours.ids)],
        )
        self.assertEqual(stats['currency_id'], self.company.currency_id.id)
        counts = {bucket: values['count'] for bucket, values in stats['buckets'].items()}
        self.assertEqual(counts, {'draft': 1, 'unpaid': 3, 'paid': 1, 'cancelled': 1})
        self.assertAlmostEqual(stats['buckets']['paid']['amount_total'], 300.0)
        self.assertAlmostEqual(stats['billed'], 200.0 + 300.0 + 1000.0)
        self.assertAlmostEqual(stats['collected'], 300.0)
        self.assertAlmostEqual(stats['outstanding'], 1200.0)
        Move = self.env['account.move']
        for bucket, domain in stats['domains'].items():
            with self.subTest(bucket=bucket):
                self.assertEqual(Move.search_count(domain), counts[bucket])
