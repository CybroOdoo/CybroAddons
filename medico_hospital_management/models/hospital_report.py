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

import json
from datetime import datetime, time
from urllib.parse import urlencode

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools.json import json_default
from odoo.tools.misc import format_amount, format_date

from .account_move import HOSPITAL_STATUS_DOMAINS
from .hr_employee import DOCTOR_DOMAIN

# The four reports, each read straight off its own operational model.
REPORT_MODELS = {
    'billing': 'account.move',
    'opd': 'hospital.opd',
    'ipd': 'hospital.ipd',
    'lab': 'hospital.lab.request',
}

REPORT_TITLES = {
    'billing': 'Billing / Revenue',
    'opd': 'Patient Visit / OPD',
    'ipd': 'IPD Admission / Discharge',
    'lab': 'Lab Test',
}

# Role-based access: groups allowed to access each report type.
REPORT_ACCESS_GROUPS = {
    'billing': [
        'medico_hospital_management.group_hospital_manager',
        'medico_hospital_management.group_hospital_billing',
        'base.group_system',
    ],
    'opd': [
        'medico_hospital_management.group_hospital_manager',
        'medico_hospital_management.group_hospital_receptionist',
        'medico_hospital_management.group_hospital_doctor',
        'medico_hospital_management.group_hospital_nurse',
        'medico_hospital_management.group_hospital_billing',
        'base.group_system',
    ],
    'ipd': [
        'medico_hospital_management.group_hospital_manager',
        'medico_hospital_management.group_hospital_receptionist',
        'medico_hospital_management.group_hospital_doctor',
        'medico_hospital_management.group_hospital_nurse',
        'medico_hospital_management.group_hospital_billing',
        'base.group_system',
    ],
    'lab': [
        'medico_hospital_management.group_hospital_manager',
        'medico_hospital_management.group_hospital_doctor',
        'medico_hospital_management.group_hospital_nurse',
        'medico_hospital_management.group_hospital_lab_technician',
        'base.group_system',
    ],
}

ALL_REPORT_GROUPS = [
    'medico_hospital_management.group_hospital_manager',
    'medico_hospital_management.group_hospital_billing',
    'medico_hospital_management.group_hospital_doctor',
    'medico_hospital_management.group_hospital_nurse',
    'medico_hospital_management.group_hospital_receptionist',
    'medico_hospital_management.group_hospital_lab_technician',
    'base.group_system',
]

# The field the period filter applies to. IPD stamps an admission with a
# Datetime; the other three carry a plain Date.
REPORT_DATE_FIELD = {
    'billing': 'date',
    'opd': 'date',
    'ipd': 'admission_date',
    'lab': 'date',
}

# The drill-down itself: one groupby per level, outermost first, with the
# records themselves as the level below the last one.
REPORT_LEVELS = {
    'billing': ['hospital_billing_type', 'date:month'],
    'opd': ['doctor_id', 'patient_id'],
    'ipd': ['ward_id', 'doctor_id'],
    'lab': ['doctor_id', 'state'],
}

# Where the patient filter lives (invoices namespace theirs).
REPORT_PATIENT_FIELD = {
    'billing': 'hospital_patient_id',
    'opd': 'patient_id',
    'ipd': 'patient_id',
    'lab': 'patient_id',
}

# The filter bar, mapped onto the field each filter narrows. The period and
# the patient search are handled on their own (they are not plain equality),
# and billing's payment status is a bucket over state/payment_state.
FILTER_FIELDS = {
    'billing': {
        'billing_type': 'hospital_billing_type',
        'invoice_role': 'hospital_invoice_role',
        'insurance_company_id': 'hospital_insurance_company_id',
    },
    'opd': {
        'doctor_id': 'doctor_id',
        'state': 'state',
    },
    'ipd': {
        'doctor_id': 'doctor_id',
        'ward_id': 'ward_id',
        'state': 'state',
    },
    'lab': {
        'doctor_id': 'doctor_id',
        'state': 'state',
        'priority': 'priority',
        'test_type_id': 'test_type_ids',
        'lab_result_status': 'test_ids.result_status',
    },
}

REPORT_ORDER = {
    'billing': 'date desc, name desc',
    'opd': 'date desc, name desc',
    'ipd': 'admission_date desc, name desc',
    'lab': 'date desc, name desc',
}

# Only whole months are offered as a drill level; keep the mapping explicit
# so a new granularity has to be given its own step here.
GRANULARITY_STEP = {
    'day': relativedelta(days=1),
    'week': relativedelta(weeks=1),
    'month': relativedelta(months=1),
    'quarter': relativedelta(months=3),
    'year': relativedelta(years=1),
}
GRANULARITY_FORMAT = {
    'day': 'd MMMM yyyy',
    'week': "'W'w yyyy",
    'month': 'MMMM yyyy',
    'quarter': 'QQQ yyyy',
    'year': 'yyyy',
}

# How many records one expanded leaf group lists on screen, and how many
# rows a printout may carry before it is cut short.
LEAF_LIMIT = 200
PRINT_ROW_LIMIT = 5000


class HospitalReport(models.AbstractModel):
    """Data behind the four hospital drill-down reports.

    One screen (the ``HospitalReportBoard`` client action) asks this model
    for a level at a time: ``get_drilldown`` returns the groups directly
    under a path of already-expanded values, or - once the path is as deep
    as ``REPORT_LEVELS`` - the records themselves. Nothing is stored; a
    report is entirely described by its ``report_type`` and a ``filters``
    dict, which is also all the PDF and the .xlsx export need, so the three
    always show the same numbers.

    The model is abstract on purpose: there is no report record to create,
    read or clean up, so the only access check is the explicit group test
    in ``_check_report_access`` (reports aggregate across the whole
    hospital, which is a manager/administrator privilege).
    """

    _name = 'hospital.report'
    _description = 'Hospital Drill-down Report'

    # ── Access ──────────────────────────────────────────────────────────── #

    @api.model
    def _check_report_access(self, report_type: str | None = None) -> None:
        """Verify the current user has permission to access reports or a specific report."""
        if self.env.su:
            return
        user = self.env.user
        if user.has_group('medico_hospital_management.group_hospital_manager') or user.has_group('base.group_system'):
            return
        if report_type:
            groups = REPORT_ACCESS_GROUPS.get(report_type)
            report_title = dict(self._report_types()).get(report_type) or REPORT_TITLES.get(report_type) or report_type
            if not groups or not any(user.has_group(g) for g in groups):
                raise AccessError(_(
                    "You do not have permission to access the %(report)s report.",
                    report=report_title,
                ))
            model_name = REPORT_MODELS.get(report_type)
            if model_name and not self.env[model_name].has_access('read'):
                raise AccessError(_(
                    "You do not have permission to read records for the %(report)s report.",
                    report=report_title,
                ))
        else:
            if not any(user.has_group(g) for g in ALL_REPORT_GROUPS):
                raise AccessError(_(
                    "You do not have permission to generate hospital reports."
                ))

    @api.model
    def _report_types(self) -> list[tuple[str, str]]:
        """The reports available to the current user, in menu order."""
        all_types = [
            ('billing', _("Billing / Revenue")),
            ('opd', _("Patient Visit / OPD")),
            ('ipd', _("IPD Admission / Discharge")),
            ('lab', _("Lab Test")),
        ]
        if self.env.su:
            return all_types
        user = self.env.user
        if user.has_group('medico_hospital_management.group_hospital_manager') or user.has_group('base.group_system'):
            return all_types
        return [
            (key, label) for key, label in all_types
            if any(user.has_group(g) for g in REPORT_ACCESS_GROUPS.get(key, []))
            and self.env[REPORT_MODELS[key]].has_access('read')
        ]

    @api.model
    def _billing_state_labels(self) -> dict:
        """Labels of the hospital status buckets built on the invoice states."""
        return {
            'draft': _("Draft"),
            'unpaid': _("Unpaid"),
            'paid': _("Paid"),
            'cancelled': _("Cancelled"),
        }

    # ── Screen configuration ────────────────────────────────────────────── #

    @api.model
    def _selection_options(self, model_name: str, field_name: str) -> list[dict]:
        """One dropdown's entries, taken from the field's own selection."""
        field = self.env[model_name]._fields[field_name]
        return [
            {'value': key, 'label': label}
            for key, label in field._description_selection(self.env)
        ]

    @api.model
    def _record_options(self, model_name: str, domain=()) -> list[dict]:
        """One dropdown's entries, taken from a (small) reference table."""
        records = self.env[model_name].sudo().search(list(domain), order='name')
        return [{'value': record.id, 'label': record.name} for record in records]

    @api.model
    def _filter_specs(self, report_type: str) -> list[dict]:
        """The dropdowns one report offers, in the order its bar shows them.

        The screen draws whatever comes back, so a filter is added here and
        in ``FILTER_FIELDS`` and it appears on the bar, in the printed
        header and in the export - nothing to change on the client.
        ``numeric`` marks the ones whose value is a record id.
        """
        model_name = REPORT_MODELS[report_type]
        if report_type == 'billing':
            specs = [
                {'name': 'billing_type', 'label': _("Service Type"),
                 'placeholder': _("All services"),
                 'options': self._selection_options(model_name, 'hospital_billing_type')},
                {'name': 'invoice_role', 'label': _("Share"),
                 'placeholder': _("Patient and insurer"),
                 'options': self._selection_options(model_name, 'hospital_invoice_role')},
                {'name': 'insurance_company_id', 'label': _("Insurance Company"),
                 'placeholder': _("All insurers"), 'numeric': True,
                 'options': self._record_options('hospital.insurance.company')},
                {'name': 'billing_state', 'label': _("Payment Status"),
                 'placeholder': _("Confirmed invoices"),
                 'options': [{'value': key, 'label': label}
                             for key, label in self._billing_state_labels().items()]},
            ]
            return self._drawable_specs(specs)
        doctor_domain = DOCTOR_DOMAIN
        user = self.env.user
        if (
            user.has_group('medico_hospital_management.group_hospital_doctor')
            and not user.has_group('medico_hospital_management.group_hospital_manager')
            and not self.env.su
            and not self.env.is_admin()
        ):
            employee = user.employee_ids[:1]
            if employee:
                doctor_domain = [('id', '=', employee.id)]
            else:
                doctor_domain = [('user_id', '=', user.id)]
        specs = [
            {'name': 'doctor_id', 'label': _("Doctor"), 'placeholder': _("All doctors"),
             'numeric': True, 'options': self._record_options('hr.employee', doctor_domain)},
        ]
        if report_type == 'ipd':
            specs.append({
                'name': 'ward_id', 'label': _("Ward"), 'placeholder': _("All wards"),
                'numeric': True, 'options': self._record_options('hospital.ward'),
            })
        specs.append({
            'name': 'state', 'label': _("Status"), 'placeholder': _("Any status"),
            'options': self._selection_options(model_name, 'state'),
        })
        if report_type == 'lab':
            specs += [
                {'name': 'test_type_id', 'label': _("Test Type"), 'placeholder': _("All tests"),
                 'numeric': True, 'options': self._record_options('hospital.lab.test.type')},
                {'name': 'priority', 'label': _("Priority"),
                 'placeholder': _("Any priority"),
                 'options': self._selection_options(model_name, 'priority')},
                {'name': 'lab_result_status', 'label': _("Result Status"),
                 'placeholder': _("Any result"),
                 'options': self._selection_options('hospital.lab.result', 'result_status')},
            ]
        return self._drawable_specs(specs)

    @api.model
    def _drawable_specs(self, specs: list[dict]) -> list[dict]:
        """Drop the dropdowns that have nothing to offer.

        A reference table can be empty - a hospital with no wards set up
        yet - and a select holding only its own placeholder is a control
        that cannot do anything.
        """
        return [spec for spec in specs if spec['options']]

    @api.model
    def get_report_config(self) -> dict:
        """Everything the report screen needs to draw its filter bar once.

        Returned to the client on load: the four report types, the filters
        each of them offers with the values behind every dropdown, and the
        company currency the billing amounts are expressed in.
        """
        self._check_report_access()
        return {
            'types': [{'value': key, 'label': label} for key, label in self._report_types()],
            'filters': {
                report_type: self._filter_specs(report_type)
                for report_type, _label in self._report_types()
            },
            'currency_id': self.env.company.currency_id.id,
        }

    # ── Columns ─────────────────────────────────────────────────────────── #

    @api.model
    def _detail_columns(self, report_type: str) -> list[dict]:
        """Columns that only a record row fills in; group rows leave them blank."""
        if report_type == 'billing':
            return [
                {'name': 'date', 'label': _("Date"), 'type': 'date'},
                {'name': 'patient', 'label': _("Patient"), 'type': 'char'},
                {'name': 'insurance', 'label': _("Insurance Company"), 'type': 'char'},
                {'name': 'status', 'label': _("Status"), 'type': 'char'},
            ]
        if report_type == 'opd':
            return [
                {'name': 'date', 'label': _("Date"), 'type': 'date'},
                {'name': 'patient', 'label': _("Patient"), 'type': 'char'},
                {'name': 'doctor', 'label': _("Doctor"), 'type': 'char'},
                {'name': 'status', 'label': _("Status"), 'type': 'char'},
            ]
        if report_type == 'ipd':
            return [
                {'name': 'date', 'label': _("Admission Date"), 'type': 'date'},
                {'name': 'discharge', 'label': _("Discharge Date"), 'type': 'date'},
                {'name': 'ward', 'label': _("Ward"), 'type': 'char'},
                {'name': 'doctor', 'label': _("Doctor"), 'type': 'char'},
                {'name': 'patient', 'label': _("Patient"), 'type': 'char'},
                {'name': 'status', 'label': _("Status"), 'type': 'char'},
            ]
        return [
            {'name': 'date', 'label': _("Date"), 'type': 'date'},
            {'name': 'doctor', 'label': _("Doctor"), 'type': 'char'},
            {'name': 'patient', 'label': _("Patient"), 'type': 'char'},
            {'name': 'status', 'label': _("Status"), 'type': 'char'},
            {'name': 'tests', 'label': _("Tests"), 'type': 'integer'},
            {'name': 'critical', 'label': _("Critical Results"), 'type': 'integer'},
        ]

    @api.model
    def _measure_columns(self, report_type: str) -> list[dict]:
        """Columns a group row aggregates - and the report totals."""
        measures = [{'name': 'count', 'label': _("Count"), 'type': 'integer'}]
        if report_type == 'billing':
            measures += [
                {'name': 'amount_total', 'label': _("Total"), 'type': 'monetary'},
                {'name': 'amount_due', 'label': _("Amount Due"), 'type': 'monetary'},
            ]
        return measures

    @api.model
    def _columns(self, report_type: str) -> list[dict]:
        """The report's table: the drill label, the detail columns, the measures."""
        return [
            {'name': 'label', 'label': _("Description"), 'type': 'label'},
            *self._detail_columns(report_type),
            *self._measure_columns(report_type),
        ]

    # ── Domain ──────────────────────────────────────────────────────────── #

    @api.model
    def _user_domain(self, report_type: str) -> list:
        """Role-based domain restrictions for the current user."""
        user = self.env.user
        if self.env.su or user.has_group('medico_hospital_management.group_hospital_manager') or user.has_group('base.group_system'):
            return []

        domain = []
        # Doctor: sees only their assigned clinical records
        if report_type in ('opd', 'ipd', 'lab') and user.has_group('medico_hospital_management.group_hospital_doctor'):
            employee = user.employee_ids[:1]
            if employee:
                domain = [('doctor_id', '=', employee.id)]
            else:
                domain = [('doctor_id.user_id', '=', user.id)]
        return domain

    @api.model
    def _period_domain(self, report_type: str, filters: dict) -> list:
        """The date-range clause, widened to whole days for IPD's Datetime."""
        field_name = REPORT_DATE_FIELD[report_type]
        date_from = fields.Date.to_date(filters.get('date_from'))
        date_to = fields.Date.to_date(filters.get('date_to'))
        if date_from and date_to and date_from > date_to:
            raise UserError(_("'Date From' must be before 'Date To'."))
        is_datetime = self.env[REPORT_MODELS[report_type]]._fields[field_name].type == 'datetime'
        domain = []
        if date_from:
            value = datetime.combine(date_from, time.min) if is_datetime else date_from
            domain.append((field_name, '>=', value))
        if date_to:
            value = datetime.combine(date_to, time.max) if is_datetime else date_to
            domain.append((field_name, '<=', value))
        return domain

    @api.model
    def _build_domain(self, report_type: str, filters: dict | None = None) -> list:
        """Search domain for one report type and its filter bar."""
        filters = filters or {}
        model_name = REPORT_MODELS[report_type]
        domain = self._user_domain(report_type) + self._period_domain(report_type, filters)
        domain.append(('company_id', 'in', self.env.companies.ids))

        patient = (filters.get('patient') or '').strip()
        if patient:
            domain.append((REPORT_PATIENT_FIELD[report_type], 'ilike', patient))

        # Every dropdown narrows by equality on one field; an x2many one
        # ("has this test type") asks whether the value is among its records.
        for name, field_name in FILTER_FIELDS[report_type].items():
            value = filters.get(name)
            if not value:
                continue
            field = self.env[model_name]._fields.get(field_name)
            if field and field.type in ('many2many', 'one2many'):
                domain.append((field_name, 'in', [value]))
            else:
                domain.append((field_name, '=', value))

        if report_type == 'billing':
            domain += [('move_type', '=', 'out_invoice'), ('hospital_billing_type', '!=', False)]
            if filters.get('billing_state'):
                domain += HOSPITAL_STATUS_DOMAINS[filters['billing_state']]
            else:
                # Same default as the report has always had: drafts are not
                # revenue, so they stay out unless asked for by name.
                domain.append(('state', '!=', 'draft'))
        return domain

    # ── Levels ──────────────────────────────────────────────────────────── #

    @api.model
    def _split_spec(self, spec: str) -> tuple[str, str]:
        """Split a groupby specification into field name and date granularity."""
        field_name, _sep, granularity = spec.partition(':')
        return field_name, granularity

    @api.model
    def _group_value(self, report_type: str, spec: str, raw_value) -> tuple:
        """Turn one ``_read_group`` value into a (JSON-safe value, label) pair.

        The value travels to the browser and comes back as the drill path,
        so it has to survive JSON: an id for a many2one, the key for a
        selection, the ISO first day for a date period.
        """
        field_name, granularity = self._split_spec(spec)
        field = self.env[REPORT_MODELS[report_type]]._fields[field_name]
        if granularity:
            if not raw_value:
                return False, _("Undated")
            start = raw_value.date() if isinstance(raw_value, datetime) else raw_value
            label = format_date(
                self.env, start, date_format=GRANULARITY_FORMAT.get(granularity, 'MMMM yyyy')
            )
            return fields.Date.to_string(start), label
        if field.type == 'many2one':
            if not raw_value:
                return False, _("Unassigned")
            return raw_value.id, raw_value.display_name
        if field.type == 'selection':
            labels = dict(field._description_selection(self.env))
            return raw_value or False, labels.get(raw_value) or _("Unset")
        return raw_value or False, str(raw_value) if raw_value else _("Unset")

    @api.model
    def _level_domain(self, report_type: str, spec: str, value) -> list:
        """Rebuild the domain leaf that a group node stands for."""
        field_name, granularity = self._split_spec(spec)
        field = self.env[REPORT_MODELS[report_type]]._fields[field_name]
        if not value:
            return [(field_name, '=', False)]
        if granularity:
            start = fields.Date.to_date(value)
            end = start + GRANULARITY_STEP[granularity]
            if field.type == 'datetime':
                return [
                    (field_name, '>=', datetime.combine(start, time.min)),
                    (field_name, '<', datetime.combine(end, time.min)),
                ]
            return [(field_name, '>=', start), (field_name, '<', end)]
        return [(field_name, '=', value)]

    @api.model
    def _path_domain(self, report_type: str, path: list | None) -> list:
        """The clauses for every group the user has already drilled into."""
        levels = REPORT_LEVELS[report_type]
        domain = []
        for depth, value in enumerate(path or []):
            domain += self._level_domain(report_type, levels[depth], value)
        return domain

    # ── Rows ────────────────────────────────────────────────────────────── #

    @api.model
    def _aggregates(self, report_type: str) -> list[str]:
        """Return SQL aggregate expressions for report measures."""
        if report_type == 'billing':
            return ['__count', 'amount_total_signed:sum', 'amount_residual_signed:sum']
        return ['__count']

    @api.model
    def _measure_values(self, report_type: str, aggregates: tuple) -> dict:
        """Map one ``_read_group`` aggregate tuple onto the measure columns.

        A sum over nothing comes back as None; the measures are numbers, so
        an empty report still totals 0 rather than a blank cell.
        """
        if report_type == 'billing':
            count, amount_total, amount_due = aggregates
            return {
                'count': count or 0,
                'amount_total': amount_total or 0.0,
                'amount_due': amount_due or 0.0,
            }
        return {'count': aggregates[0] or 0}

    @api.model
    def _group_rows(self, report_type: str, domain: list, depth: int) -> list[dict]:
        """The groups at ``depth``, already sorted the way they are shown."""
        levels = REPORT_LEVELS[report_type]
        spec = levels[depth]
        _field_name, granularity = self._split_spec(spec)
        model = self.env[REPORT_MODELS[report_type]]
        groups = model._read_group(domain, [spec], self._aggregates(report_type))

        rows = []
        for raw_value, *aggregates in groups:
            value, label = self._group_value(report_type, spec, raw_value)
            rows.append({
                'is_group': True,
                'level': depth,
                'value': value,
                'label': label,
                'has_children': True,
                'values': self._measure_values(report_type, tuple(aggregates)),
            })
        if granularity:
            # A period reads in order; everything else leads with its biggest group.
            rows.sort(key=lambda row: row['value'] or '')
        else:
            rows.sort(key=lambda row: row['values']['count'], reverse=True)
        return rows

    @api.model
    def _record_rows(self, report_type: str, domain: list, limit: int | None = LEAF_LIMIT) -> list[dict]:
        """The records themselves, as the deepest rows of the drill-down."""
        depth = len(REPORT_LEVELS[report_type])
        model = self.env[REPORT_MODELS[report_type]]
        records = model.search(domain, order=REPORT_ORDER[report_type], limit=limit)
        rows = []
        if report_type == 'billing':
            status_labels = self._billing_state_labels()
            payment_labels = dict(
                records._fields['payment_state']._description_selection(self.env)
            )
            for record in records:
                bucket = record._hospital_status_bucket(record.state, record.payment_state)
                rows.append({
                    'is_group': False,
                    'level': depth,
                    'id': record.id,
                    'label': record.name,
                    'values': {
                        'date': record.invoice_date or record.date,
                        'patient': record.hospital_patient_id.name,
                        'insurance': record.hospital_insurance_company_id.name or _("N/A"),
                        'status': status_labels.get(bucket)
                                  or payment_labels.get(record.payment_state, ''),
                        'amount_total': record.amount_total_signed,
                        'amount_due': record.amount_residual_signed,
                    },
                })
            return rows

        state_labels = dict(records._fields['state']._description_selection(self.env))
        for record in records:
            values = {
                'patient': record.patient_id.name,
                'doctor': record.doctor_id.name,
                'status': state_labels.get(record.state, ''),
            }
            if report_type == 'ipd':
                values['date'] = record.admission_date
                values['discharge'] = record.discharge_date
                values['ward'] = record.ward_id.name
            else:
                values['date'] = record.date
            if report_type == 'lab':
                values['tests'] = len(record.test_ids)
                values['critical'] = len(
                    record.test_ids.filtered(lambda test: test.result_status == 'critical')
                )
            rows.append({
                'is_group': False,
                'level': depth,
                'id': record.id,
                'label': record.name,
                'values': values,
            })
        return rows

    @api.model
    def _totals(self, report_type: str, domain: list) -> dict:
        """The report footer: the measures over everything the filters match."""
        model = self.env[REPORT_MODELS[report_type]]
        groups = model._read_group(domain, [], self._aggregates(report_type))
        if not groups:
            return dict.fromkeys(
                (column['name'] for column in self._measure_columns(report_type)), 0
            )
        return self._measure_values(report_type, tuple(groups[0]))

    # ── Screen ──────────────────────────────────────────────────────────── #

    @api.model
    def get_drilldown(self, report_type: str, filters: dict | None = None,
                      path: list | None = None) -> dict:
        """One level of the drill-down, for the screen.

        ``path`` holds the group values already expanded, outermost first.
        While it is shorter than ``REPORT_LEVELS`` the answer is the groups
        below it; once it is as deep, the records themselves come back.
        """
        self._check_report_access(report_type)
        if report_type not in REPORT_MODELS:
            raise UserError(_("Unknown report type: %s", report_type))
        path = path or []
        domain = self._build_domain(report_type, filters) + self._path_domain(report_type, path)
        depth = len(path)
        if depth < len(REPORT_LEVELS[report_type]):
            rows = self._group_rows(report_type, domain, depth)
            truncated = False
        else:
            rows = self._record_rows(report_type, domain)
            truncated = len(rows) == LEAF_LIMIT
        return {
            'res_model': REPORT_MODELS[report_type],
            'rows': rows,
            'truncated': truncated,
        }

    @api.model
    def get_tree(self, report_type: str, filters: dict | None = None) -> dict:
        """The whole drill-down at once, for the screen's "Expand all".

        The rows come back flat and in display order, each carrying the
        path it sits at, so the screen can rebuild the hierarchy and still
        collapse and re-open any single branch afterwards.
        """
        self._check_report_access(report_type)
        if report_type not in REPORT_MODELS:
            raise UserError(_("Unknown report type: %s", report_type))
        rows = []
        self._print_rows(report_type, filters or {}, [], 0, rows)
        return {
            'res_model': REPORT_MODELS[report_type],
            'rows': rows,
            'truncated': len(rows) >= PRINT_ROW_LIMIT,
        }

    @api.model
    def get_report(self, report_type: str, filters: dict | None = None) -> dict:
        """The report as the screen first draws it: columns, top level, totals."""
        self._check_report_access(report_type)
        if report_type not in REPORT_MODELS:
            raise UserError(_("Unknown report type: %s", report_type))
        domain = self._build_domain(report_type, filters)
        return {
            'res_model': REPORT_MODELS[report_type],
            'columns': self._columns(report_type),
            'rows': self._group_rows(report_type, domain, 0),
            'totals': self._totals(report_type, domain),
        }

    # ── Printing ────────────────────────────────────────────────────────── #

    @api.model
    def _print_rows(self, report_type: str, filters: dict, path: list,
                    depth: int, out: list) -> None:
        """Walk the whole drill-down into a flat list of indented rows."""
        if len(out) >= PRINT_ROW_LIMIT:
            return
        domain = self._build_domain(report_type, filters) + self._path_domain(report_type, path)
        if depth >= len(REPORT_LEVELS[report_type]):
            for row in self._record_rows(report_type, domain, limit=PRINT_ROW_LIMIT - len(out)):
                out.append({**row, 'path': path})
            return
        for row in self._group_rows(report_type, domain, depth):
            child_path = [*path, row['value']]
            out.append({**row, 'path': child_path})
            self._print_rows(report_type, filters, child_path, depth + 1, out)
            if len(out) >= PRINT_ROW_LIMIT:
                return

    @api.model
    def _filter_lines(self, report_type: str, filters: dict) -> list[str]:
        """The filter bar, spelled out for the printed header.

        Every dropdown the screen drew and the user set gets a line, under
        its own label and with the chosen entry's own wording - so a filter
        added to ``_filter_specs`` shows up on the printout too.
        """
        lines = []
        date_from = fields.Date.to_date(filters.get('date_from'))
        date_to = fields.Date.to_date(filters.get('date_to'))
        if date_from or date_to:
            lines.append(_(
                "Period: %(date_from)s to %(date_to)s",
                date_from=format_date(self.env, date_from) if date_from else _("the start"),
                date_to=format_date(self.env, date_to) if date_to else _("today"),
            ))
        for spec in self._filter_specs(report_type):
            value = filters.get(spec['name'])
            if not value:
                continue
            chosen = next(
                (option['label'] for option in spec['options'] if option['value'] == value),
                value,
            )
            lines.append(_("%(label)s: %(value)s", label=spec['label'], value=chosen))
        if (filters.get('patient') or '').strip():
            lines.append(_("Patient: %s", filters['patient'].strip()))
        return lines

    @api.model
    def get_print_data(self, report_type: str, filters: dict | None = None) -> dict:
        """The entire drill-down, expanded, for the PDF and the .xlsx export.

        Same columns, same rows and same totals the screen shows - only
        every level is already open, since paper has nothing to click.
        """
        self._check_report_access(report_type)
        if report_type not in REPORT_MODELS:
            raise UserError(_("Unknown report type: %s", report_type))
        filters = filters or {}
        rows = []
        self._print_rows(report_type, filters, [], 0, rows)
        return {
            'report_type': report_type,
            'title': dict(self._report_types()).get(report_type) or REPORT_TITLES.get(report_type) or report_type,
            'filter_lines': self._filter_lines(report_type, filters),
            'columns': self._columns(report_type),
            'rows': rows,
            'totals': self._totals(report_type, self._build_domain(report_type, filters)),
            'truncated': len(rows) >= PRINT_ROW_LIMIT,
        }

    @api.model
    def _check_has_records(self, report_type: str, filters: dict | None = None) -> None:
        """Refuse to print an empty report - one count, not a whole tree."""
        if report_type not in REPORT_MODELS:
            raise UserError(_("Unknown report type: %s", report_type))
        domain = self._build_domain(report_type, filters or {})
        if not self._totals(report_type, domain)['count']:
            raise UserError(_("No records match the selected filters."))

    @api.model
    def format_cell(self, column: dict, value) -> str:
        """Render one cell the way the PDF shows it (the screen formats its own)."""
        if value is None or value is False or value == '':
            return ''
        if column['type'] == 'date':
            return format_date(self.env, value)
        if column['type'] == 'monetary':
            return format_amount(self.env, value, self.env.company.currency_id)
        return str(value)

    @api.model
    def action_print_pdf(self, report_type: str, filters: dict | None = None):
        """Open the printable report for the current filters.

        The report carries its whole payload in ``data`` - there is no
        record behind a report here, only a type and a set of filters.
        """
        self._check_report_access(report_type)
        self._check_has_records(report_type, filters)
        # Only the type and the filters travel in the URL; the parser asks
        # for the rows again, so what is printed is built server-side.
        return self.env.ref(
            'medico_hospital_management.action_report_hospital_summary'
        ).report_action([], data={'report_type': report_type, 'filters': filters or {}})

    @api.model
    def action_export_xlsx(self, report_type: str, filters: dict | None = None):
        """Send the browser to the route that streams the same report as .xlsx.

        The filters travel in the query string rather than in a stored
        record, so the download is a plain GET the user can also bookmark.
        """
        self._check_report_access(report_type)
        self._check_has_records(report_type, filters)
        # The filters may hold real dates (from the browser they are already
        # ISO strings); json_default writes them the way Odoo reads them back.
        query = urlencode({
            'report_type': report_type,
            'filters': json.dumps(filters or {}, default=json_default),
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/medico_hospital_management/report/xlsx?{query}',
            'target': 'download',
        }
