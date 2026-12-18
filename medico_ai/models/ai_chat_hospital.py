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
import logging
import re

from odoo import api, models
from odoo.api import ormcache
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

from .ai_chat_creator import _is_time_field, _parse_time_to_float

_logger = logging.getLogger(__name__)

HOSPITAL_ACTION_PREFIX = 'medico_hospital_management.'

# the invoices of the hospital, as its billing screens and reports filter them
HOSPITAL_INVOICE_DOMAIN = [('move_type', '=', 'out_invoice'), ('hospital_billing_type', '!=', False)]

# The records each screen of the hospital shows: its menus open client actions (boards and
# dashboards), not window actions, so the words of these menus ("OPD Consultations", "Nurses",
# "Lab Invoices") are told here. By tag (without the module prefix): the model, the records of
# it the screen shows, and the keys of the action context pinning the screen to a part of them
# (the billing type of "OPD Invoices", the role of "Nurses"), with the field they filter on.
HOSPITAL_SCREENS = {
    'PatientBoard': ('hospital.patient', [], {}),
    'PatientsDashboard': ('hospital.patient', [], {}),
    'AppointmentBoard': ('hospital.appointment', [], {}),
    'AppointmentsDashboard': ('hospital.appointment', [], {}),
    'Consultation': ('hospital.opd', [], {}),
    'OpdBoard': ('hospital.opd', [], {}),
    'IpdBoard': ('hospital.ipd', [], {}),
    'PrescriptionBoard': ('hospital.prescription', [], {}),
    'WardBoard': ('hospital.ward', [], {}),
    'LabBoard': ('hospital.lab.request', [], {}),
    'LabTestTypeBoard': ('hospital.lab.test.type', [], {}),
    'InsuranceBoard': ('hospital.insurance.company', [], {}),
    'SpecializationBoard': ('hospital.specialization', [], {}),
    'BillingBoard': ('account.move', HOSPITAL_INVOICE_DOMAIN, {'default_type': 'hospital_billing_type'}),
    # doctors and the other staff are employees holding a hospital role
    'DoctorBoard': ('hr.employee', [('hospital_role', '=', 'doctor')], {}),
    'DoctorsDashboard': ('hr.employee', [('hospital_role', '=', 'doctor')], {}),
    'StaffBoard': ('hr.employee', [('hospital_role', '!=', False)], {'default_role': 'hospital_role'}),
}

# the report screen shows one model per report type (see hospital.report)
HOSPITAL_REPORTS = {
    'billing': ('account.move', HOSPITAL_INVOICE_DOMAIN),
    'opd': ('hospital.opd', []),
    'ipd': ('hospital.ipd', []),
    'lab': ('hospital.lab.request', []),
}


class AiChatHospital(models.AbstractModel):
    """ The screens of the hospital, as data the assistant answers on: "OPD invoices of
    this month" are the invoices the menu OPD Invoices shows, "nurses on duty" the
    employees of the menu Nurses. """
    _inherit = 'ai.chat.assistant'

    @api.model
    def _get_client_action_target(self, menu, action):
        tag = action.tag or ''
        if not tag.startswith(HOSPITAL_ACTION_PREFIX):
            return super()._get_client_action_target(menu, action)
        screen = tag.removeprefix(HOSPITAL_ACTION_PREFIX)
        try:
            context = safe_eval(action.context or '{}', self._get_eval_context()) or {}
        except Exception as error:  # noqa: BLE001 - a context depending on the web client
            _logger.info("Medico AI: context of the hospital screen %s ignored: %s", screen, error)
            context = {}
        if screen == 'HospitalReportBoard':
            if context.get('report_type') not in HOSPITAL_REPORTS:
                return None
            model_name, domain = HOSPITAL_REPORTS[context['report_type']]
        elif screen in HOSPITAL_SCREENS:
            model_name, domain, pinned = HOSPITAL_SCREENS[screen]
            domain = list(domain) + [(field_name, '=', context[key]) for key, field_name in pinned.items()
                                     if context.get(key)]
        else:
            # dashboards across several models, the personal dashboard, quick access
            return None
        return model_name, action.name or menu.name, repr(domain) if domain else '', '', False

    @api.model
    def _get_model_catalog(self):
        catalog = super()._get_model_catalog()
        search_view = self.env.ref('medico_hospital_management.hospital_bed_view_search', raise_if_not_found=False)
        bed_search_view_id = search_view.id if search_view else False
        bed_menu = ('Ward Management/Beds', '', '', bed_search_view_id, (('bed', 3.0), ('beds', 3.0)))

        adjusted = []
        for model_name, label, words, menus in catalog:
            if model_name == 'hospital.ward':
                # hospital.ward represents wards: remove 'bed' keywords from its menu words so it does not
                # shadow hospital.bed when users ask for beds
                clean_menus = []
                for path, domain, context, s_id, m_words in menus:
                    clean_m_words = tuple((w, wt) for w, wt in m_words if w not in ('bed', 'beds'))
                    clean_menus.append((path, domain, context, s_id, clean_m_words))
                adjusted.append((model_name, label, words, tuple(clean_menus)))
            elif model_name == 'hospital.bed':
                # ensure hospital.bed has the Beds menu in its catalog entry
                has_beds_menu = any('bed' in (m[0] or '').lower() for m in menus)
                bed_menus = menus if has_beds_menu else (menus + (bed_menu,))
                has_bed_word = any(w == 'bed' for w, _wt in words)
                bed_words = words if has_bed_word else (words + (('bed', 3.0), ('beds', 3.0)))
                adjusted.append((model_name, label, bed_words, bed_menus))
            else:
                adjusted.append((model_name, label, words, menus))
        return tuple(adjusted)

    @api.model
    def _choose_candidate(self, question, candidates, usage, keywords=None, extra=()):
        # Disambiguate beds vs wards if question explicitly asks for beds or wards
        q_lower = (question or '').lower()
        asks_beds = bool(re.search(r'\bbeds?\b', q_lower))
        asks_wards = bool(re.search(r'\bwards?\b', q_lower))
        if asks_beds and candidates:
            # If asking for beds (e.g. "free beds in General Ward A", "available beds in ICU", "show beds"),
            # unless explicitly asking for wards (e.g. "wards with beds", "which wards have available beds")
            if not re.search(r'\b(?:wards?\s+with|which\s+wards?|list\s+(?:all\s+)?wards?)\b', q_lower):
                bed_cand = next((c for c in candidates if c.get('model') == 'hospital.bed'), None)
                if bed_cand:
                    return bed_cand
        if asks_wards and not asks_beds and candidates:
            ward_cand = next((c for c in candidates if c.get('model') == 'hospital.ward'), None)
            if ward_cand:
                return ward_cand
        try:
            return super()._choose_candidate(question, candidates, usage, keywords=keywords, extra=extra)
        except UserError:
            return candidates[0] if candidates else None

    @api.model
    def _get_model_options(self, Model, search_view_id=False):
        options = super()._get_model_options(Model, search_view_id=search_view_id)
        if Model._name == 'hospital.bed':
            options['names'].setdefault('ward_id', self.env._("Ward"))
            options['names'].setdefault('patient_id', self.env._("Patient"))
            options['names'].setdefault('name', self.env._("Bed Number"))
        return options

    @api.model
    def _extract_values(self, question, Model, create_fields, usage=None):
        values = super()._extract_values(question, Model, create_fields, usage=usage)
        if Model._name == 'hospital.appointment' and 'appointment_time' in create_fields and 'appointment_time' not in values:
            m = re.search(r'\b(\d{1,2}:\d{2}(?::\d{2})?\s*(?:am|pm)?|\d{1,2}h\d{2})\b', question or '', re.IGNORECASE)
            if m:
                time_str = m.group(1)
                try:
                    time_val = _parse_time_to_float(time_str)
                    values['appointment_time'] = time_val
                    values.setdefault('$from', {})['appointment_time'] = time_str
                except (TypeError, ValueError):
                    pass
        return values

    @api.model
    def _get_search_filters(self, Model, search_view_id=False):
        filters = super()._get_search_filters(Model, search_view_id)
        if Model._name == 'hospital.patient':
            group = max((f['group'] for f in filters.values()), default=0) + 1
            filters.setdefault('gender_female', {
                'domain': "[('gender', '=', 'female')]",
                'label': self.env._("Female"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('gender_male', {
                'domain': "[('gender', '=', 'male')]",
                'label': self.env._("Male"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('gender_other', {
                'domain': "[('gender', '=', 'other')]",
                'label': self.env._("Other Gender"),
                'group': group,
                'hidden': False,
            })
        elif Model._name == 'hospital.bed':
            group = max((f['group'] for f in filters.values()), default=0) + 1
            filters.setdefault('bed_state_available', {
                'domain': "[('state', '=', 'available')]",
                'label': self.env._("Available"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('bed_state_occupied', {
                'domain': "[('state', '=', 'occupied')]",
                'label': self.env._("Occupied"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('bed_state_maintenance', {
                'domain': "[('state', '=', 'maintenance')]",
                'label': self.env._("Under Maintenance"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('bed_state_reserved', {
                'domain': "[('state', '=', 'reserved')]",
                'label': self.env._("Reserved"),
                'group': group,
                'hidden': False,
            })
        elif Model._name == 'hospital.lab.request':
            group = max((f['group'] for f in filters.values()), default=0) + 1
            filters.setdefault('pending', {
                'domain': "[('state', 'in', ['draft', 'requested', 'sample_collected', 'in_progress'])]",
                'label': self.env._("Pending"),
                'group': group,
                'hidden': False,
            })
        elif Model._name == 'hospital.appointment':
            group = max((f['group'] for f in filters.values()), default=0) + 1
            filters.setdefault('type_emergency', {
                'domain': "[('appointment_type', '=', 'emergency')]",
                'label': self.env._("Emergency"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('type_opd', {
                'domain': "[('appointment_type', '=', 'opd')]",
                'label': self.env._("OPD Consultation"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('type_followup', {
                'domain': "[('appointment_type', '=', 'followup')]",
                'label': self.env._("Follow-up"),
                'group': group,
                'hidden': False,
            })
            filters.setdefault('type_procedure', {
                'domain': "[('appointment_type', '=', 'procedure')]",
                'label': self.env._("Procedure"),
                'group': group,
                'hidden': False,
            })
        return filters

    @api.model
    def _parse_patient_age_condition(self, question):
        """ Parse age comparison filters from natural language for patient queries. """
        q = (question or '').lower()
        # between X and Y years
        m = re.search(r'\b(?:between|from)\s+(\d+)\s*(?:and|to|-)\s*(\d+)\s*(?:years|years\s+old|yrs)?\b', q)
        if m:
            low, high = int(m.group(1)), int(m.group(2))
            return [('age', '>=', low), ('age', '<=', high)], self.env._("Age between %(low)s and %(high)s", low=low, high=high)

        # older than / greater than / more than / above / over / >
        m = re.search(r'\b(?:older\s+than|greater\s+than|more\s+than|above|over|>)\s*(\d+)\s*(?:years|years\s+old|yrs)?\b', q)
        if m:
            val = int(m.group(1))
            return [('age', '>', val)], self.env._("Age > %(val)s", val=val)

        # at least / >= / X years or older
        m = re.search(r'\b(?:at\s+least|minimum\s+of|minimum|>=)\s*(\d+)\s*(?:years|years\s+old|yrs)?\b', q)
        if not m:
            m = re.search(r'\b(\d+)\s*(?:years|years\s+old|yrs)?\s*(?:or\s+older|and\s+older|\+)\b', q)
        if m:
            val = int(m.group(1))
            return [('age', '>=', val)], self.env._("Age >= %(val)s", val=val)

        # younger than / less than / under / below / <
        m = re.search(r'\b(?:younger\s+than|less\s+than|under|below|<)\s*(\d+)\s*(?:years|years\s+old|yrs)?\b', q)
        if m:
            val = int(m.group(1))
            return [('age', '<', val)], self.env._("Age < %(val)s", val=val)

        # at most / <= / X years or younger
        m = re.search(r'\b(?:at\s+most|maximum\s+of|maximum|<=)\s*(\d+)\s*(?:years|years\s+old|yrs)?\b', q)
        if not m:
            m = re.search(r'\b(\d+)\s*(?:years|years\s+old|yrs)?\s*(?:or\s+younger|and\s+younger)\b', q)
        if m:
            val = int(m.group(1))
            return [('age', '<=', val)], self.env._("Age <= %(val)s", val=val)

        # aged X / age of X / age = X / X years old
        m = re.search(r'\b(?:aged|age\s+of|age\s*=)\s*(\d+)\s*(?:years|years\s+old|yrs)?\b', q)
        if not m:
            m = re.search(r'\b(\d+)\s*(?:years\s+old|year-old)\b', q)
        if m:
            val = int(m.group(1))
            return [('age', '=', val)], self.env._("Age = %(val)s", val=val)

        return None, None

    @api.model
    def _find_ward_in_question(self, question):
        """ Find any hospital ward referenced by name or code in a question. """
        if not question or 'hospital.ward' not in self.env:
            return None
        wards = self.env['hospital.ward'].search([])
        sorted_wards = sorted(wards, key=lambda w: len(w.name or ''), reverse=True)
        q_lower = question.lower()
        for ward in sorted_wards:
            if ward.name:
                w_name = ward.name.lower()
                if re.search(rf'\b{re.escape(w_name)}\b', q_lower):
                    return ward
                if w_name.endswith(' ward'):
                    base_name = w_name.removesuffix(' ward').strip()
                    if len(base_name) > 3 and re.search(rf'\b{re.escape(base_name)}\b', q_lower):
                        return ward
            if ward.code:
                w_code = ward.code.lower()
                if re.search(rf'\b{re.escape(w_code)}(?!\s*-\s*\d+)\b', q_lower):
                    return ward
        return None

    @api.model
    def _get_plan(self, question, candidate, usage):
        model_name = candidate.get('model')
        if model_name and 'label' not in candidate and model_name in self.env:
            candidate['label'] = self.env[model_name]._description or model_name
        try:
            plan = super()._get_plan(question, candidate, usage)
        except UserError:
            search_view_id = candidate.get('search_view_id') or False
            plan = {
                'question': question,
                'model': model_name,
                'menu_path': candidate.get('path') or '',
                'menu_domain': candidate.get('domain') or '',
                'menu_context': candidate.get('context') or '',
                'search_view_id': search_view_id,
                'mode': 'count' if re.search(r'\b(how many|count|number of)\b', (question or '').lower()) else 'list',
                'filters': [],
                'date_field': 'none',
                'period': 'none',
                'sort': 'none',
                'direction': 'desc',
                'measure': 'none',
                'aggregator': 'sum',
                'group_by': 'none',
                'granularity': 'month',
                'limit': self._extract_limit(question),
                'depth': 'data',
                'depth_confidence': 1.0,
                'name_field': False,
                'name_text': False,
                'link_field': False,
                'subject_label': False,
                'source_label': False,
            }
        if model_name == 'hospital.patient':
            q_lower = (question or '').lower()
            if re.search(r'\b(female|women|woman|girls?)\b', q_lower):
                if 'gender_female' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('gender_female')
            elif re.search(r'\b(male|men|man|boys?)\b', q_lower):
                if 'gender_male' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('gender_male')
            elif re.search(r'\bother\s+gender\b', q_lower):
                if 'gender_other' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('gender_other')

            age_domain, age_label = self._parse_patient_age_condition(question)
            if age_domain:
                plan['patient_age_domain'] = age_domain
                plan['patient_age_label'] = age_label

        elif model_name == 'hospital.bed':
            q_lower = (question or '').lower()
            if re.search(r'\b(available|open|free|vacant|unoccupied)\b', q_lower):
                if 'bed_state_available' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('bed_state_available')
            elif re.search(r'\b(occupied|taken|busy)\b', q_lower):
                if 'bed_state_occupied' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('bed_state_occupied')
            elif re.search(r'\b(maintenance)\b', q_lower):
                if 'bed_state_maintenance' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('bed_state_maintenance')
            elif re.search(r'\b(reserved)\b', q_lower):
                if 'bed_state_reserved' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('bed_state_reserved')

            # If a specific ward is mentioned in the question, restrict beds to that ward
            if not plan.get('name_text') or plan.get('name_field') == 'ward_id':
                matched_ward = self._find_ward_in_question(question)
                if matched_ward:
                    plan['names_record'] = True
                    plan['name_choice'] = 'ward_id'
                    plan['name_field'] = 'ward_id'
                    plan['name_text'] = matched_ward.name

        elif model_name == 'hospital.lab.request':
            q_lower = (question or '').lower()
            if re.search(r'\b(pending|open|active|in\s*progress|processing)\b', q_lower):
                if 'pending' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('pending')
            elif re.search(r'\bdraft\b', q_lower):
                if 'draft' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('draft')
            elif re.search(r'\b(results?\s+ready|completed|done)\b', q_lower):
                if 'done' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('done')
            elif re.search(r'\bcancel+ed\b', q_lower):
                if 'cancelled' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('cancelled')

        elif model_name == 'hospital.appointment':
            q_lower = (question or '').lower()
            if re.search(r'\b(emergency|urgent)\b', q_lower):
                if 'type_emergency' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('type_emergency')
                # If asking for emergency appointments generally, do not restrict to an unrelated record name from history
                if plan.get('name_text') and not re.search(r'\b(?:apt/\d+|patient|dr\.?|doctor)\b', q_lower):
                    if not re.search(rf'\b{re.escape(str(plan["name_text"]).lower())}\b', q_lower):
                        plan['name_text'] = False
                        plan['name_field'] = False
                        plan['names_record'] = False
            elif re.search(r'\b(follow\s*-?\s*up)\b', q_lower):
                if 'type_followup' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('type_followup')
            elif re.search(r'\b(opd|consultation)\b', q_lower):
                if 'type_opd' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('type_opd')
            elif re.search(r'\b(procedure)\b', q_lower):
                if 'type_procedure' not in plan.get('filters', []):
                    plan.setdefault('filters', []).append('type_procedure')

        return plan

    @api.model
    def _prepare_query(self, plan):
        query = super()._prepare_query(plan)
        if plan.get('patient_age_domain'):
            query['domain'] = Domain.AND([query['domain'], Domain(plan['patient_age_domain'])])
            if plan.get('patient_age_label'):
                query['title'] = f"{query['title']} · {plan['patient_age_label']}"
        return query
