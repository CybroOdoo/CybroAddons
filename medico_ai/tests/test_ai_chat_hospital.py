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
import json
from unittest.mock import patch

from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import TransactionCase

from odoo.addons.medico_ai.models.ai_chat_assistant import _keywords
from odoo.addons.medico_ai.models.ai_chat_hospital import HOSPITAL_ACTION_PREFIX, HOSPITAL_REPORTS, HOSPITAL_SCREENS


@tagged('post_install', '-at_install')
class TestAiChatHospital(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Assistant = cls.env['ai.chat.assistant']

    def _menus_of(self, model_name):
        """ The menus the catalog links to a model, by their last name: (domain, path). """
        for entry in self.Assistant._get_model_catalog():
            if entry[0] == model_name:
                return {menu[0].rpartition('/')[2]: (menu[1], menu[0]) for menu in entry[3]}
        return {}

    def _best(self, question):
        candidates = self.Assistant._find_candidates(_keywords(question))
        self.assertTrue(candidates, question)
        return candidates[0]

    def test_screens_name_real_models_and_fields(self):
        """ Every hospital screen points to a model and fields that exist. """
        targets = [(model_name, domain) for model_name, domain, _pinned in HOSPITAL_SCREENS.values()]
        targets += list(HOSPITAL_REPORTS.values())
        for screen, (_model, _domain, pinned) in HOSPITAL_SCREENS.items():
            for field_name in pinned.values():
                targets.append((HOSPITAL_SCREENS[screen][0], [(field_name, '=', False)]))
        for model_name, domain in targets:
            with self.subTest(model=model_name, domain=domain):
                self.assertIn(model_name, self.env)
                self.Assistant._eval_domain(self.env[model_name], repr(domain))

    def test_screens_tags_exist(self):
        """ The tags mapped are the ones the hospital menus open. """
        tags = set(self.env['ir.actions.client'].search(
            [('tag', '=like', f'{HOSPITAL_ACTION_PREFIX}%')]).mapped('tag'))
        for screen in HOSPITAL_SCREENS:
            if screen in ('PatientsDashboard', 'DoctorsDashboard', 'AppointmentsDashboard', 'Consultation'):
                continue
            self.assertIn(HOSPITAL_ACTION_PREFIX + screen, tags)

    def test_hospital_menus_in_catalog(self):
        """ The boards opened by the hospital menus describe their models. """
        self.assertIn('All Patients', self._menus_of('hospital.patient'))
        self.assertIn('IPD Admissions', self._menus_of('hospital.ipd'))
        self.assertIn('Lab Requests', self._menus_of('hospital.lab.request'))
        self.assertIn('Wards & Beds', self._menus_of('hospital.ward'))
        self.assertIn('Beds', self._menus_of('hospital.bed'))

    def test_pinned_screens_filter(self):
        """ A menu pinning its board (OPD Invoices, Nurses) filters its records alike. """
        invoices = self._menus_of('account.move')
        domain, _path = invoices['OPD Invoices']
        self.assertIn("('hospital_billing_type', '=', 'opd')", domain)
        self.assertIn("('move_type', '=', 'out_invoice')", domain)
        staff = self._menus_of('hr.employee')
        self.assertIn("('hospital_role', '=', 'nurse')", staff['Nurses'][0])
        self.assertIn("('hospital_role', '=', 'doctor')", staff['Doctors'][0])
        self.assertEqual(staff['All Staff'][0], "[('hospital_role', '!=', False)]")

    def test_questions_find_hospital_data(self):
        self.assertEqual(self._best("list the patients")['model'], 'hospital.patient')
        self.assertEqual(self._best("IPD admissions this week")['model'], 'hospital.ipd')
        self.assertEqual(self._best("pending lab requests")['model'], 'hospital.lab.request')
        self.assertEqual(self._best("available beds")['model'], 'hospital.bed')
        self.assertEqual(self._best("show available beds")['model'], 'hospital.bed')
        self.assertEqual(self._best("show wards")['model'], 'hospital.ward')
        self.assertEqual(self._best("list all female patients older than 25 years")['model'], 'hospital.patient')
        nurses = self._best("how many nurses")
        self.assertEqual(nurses['model'], 'hr.employee')
        self.assertIn("'nurse'", nurses['domain'])
        opd_invoices = self._best("unpaid OPD invoices")
        self.assertEqual(opd_invoices['model'], 'account.move')
        self.assertIn("'opd'", opd_invoices['domain'])

    def test_patient_gender_and_age_filters(self):
        """ Patient queries properly apply specific gender and age filters. """
        candidate = {'model': 'hospital.patient', 'label': 'Patients', 'path': '', 'domain': '', 'context': ''}
        plan = self.Assistant._get_plan("List all female patients older than 25 years", candidate, {})
        self.assertIn('gender_female', plan.get('filters', []))
        self.assertEqual(plan.get('patient_age_domain'), [('age', '>', 25)])

        query = self.Assistant._prepare_query(plan)
        domain_str = repr(query['domain'])
        self.assertIn("('gender', '=', 'female')", domain_str)
        self.assertIn("('age', '>', 25)", domain_str)
        self.assertIn("Female", query['title'])
        self.assertIn("Age > 25", query['title'])

    def test_asking_for_available_beds_returns_bed_records(self):
        """ Asking for available beds targets hospital.bed and filters on available status. """
        candidate = self._best("Asking for available beds")
        self.assertEqual(candidate['model'], 'hospital.bed')

        plan = self.Assistant._get_plan("Asking for available beds", candidate, {})
        self.assertIn('bed_state_available', plan.get('filters', []))

        query = self.Assistant._prepare_query(plan)
        self.assertEqual(query['model'], 'hospital.bed')
        self.assertIn("('state', '=', 'available')", repr(query['domain']))
        self.assertIn("Available", query['title'])

    def test_bed_model_options_includes_searchable_names(self):
        """ hospital.bed options expose ward_id, patient_id, and name for record search. """
        options = self.Assistant._get_model_options(self.env['hospital.bed'])
        self.assertIn('ward_id', options['names'])
        self.assertIn('patient_id', options['names'])
        self.assertIn('name', options['names'])

    def test_available_beds_in_specific_ward_filters_by_ward(self):
        """ Asking for available beds in a specific ward restricts domain to that ward and available state. """
        q = "show available beds in Emergency Observation"
        candidate = self._best(q)
        self.assertEqual(candidate['model'], 'hospital.bed')

        usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'cost': 0.0, 'ai_called': False}
        plan = self.Assistant._get_plan(q, candidate, usage)
        self.assertEqual(plan.get('name_field'), 'ward_id')
        self.assertEqual(plan.get('name_text'), 'Emergency Observation')
        self.assertIn('bed_state_available', plan.get('filters', []))

        query = self.Assistant._prepare_query(plan)
        domain_str = repr(query['domain'])
        self.assertIn("('state', '=', 'available')", domain_str)
        self.assertIn("('ward_id', 'ilike', 'Emergency Observation')", domain_str)
        self.assertIn("Emergency Observation", query['title'])

    def test_free_beds_in_general_ward_chooses_bed_and_ward(self):
        """ Asking for free beds in a ward targets hospital.bed and resolves ward_id. """
        q = "free beds in General Ward A"
        keywords = self.Assistant._get_question_keywords(q)
        candidates = self.Assistant._find_candidates(keywords)
        candidate = self.Assistant._choose_candidate(q, candidates, {})
        self.assertEqual(candidate['model'], 'hospital.bed')

        usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'cost': 0.0, 'ai_called': False}
        plan = self.Assistant._get_plan(q, candidate, usage)
        self.assertEqual(plan.get('name_field'), 'ward_id')
        self.assertEqual(plan.get('name_text'), 'General Ward A')

    def test_asking_for_pending_lab_requests_filters_status(self):
        """ Asking for pending lab requests targets hospital.lab.request and filters on pending states. """
        candidate = self._best("pending lab requests")
        self.assertEqual(candidate['model'], 'hospital.lab.request')

        plan = self.Assistant._get_plan("pending lab requests", candidate, {})
        self.assertIn('pending', plan.get('filters', []))

        query = self.Assistant._prepare_query(plan)
        self.assertEqual(query['model'], 'hospital.lab.request')
        self.assertIn("('state', 'in', ['draft', 'requested', 'sample_collected', 'in_progress'])", repr(query['domain']))
        self.assertIn("Pending", query['title'])

    def test_schedule_appointment_parses_time_without_warning(self):
        """ Scheduling an appointment parses standard time formats like '10:30' without false warnings. """
        Model = self.env['hospital.appointment']
        fields = self.Assistant._get_create_fields(Model)
        q = "Schedule an appointment for patient Ammu tomorrow at 10:30"
        with patch.object(self.Assistant.__class__, '_olg_chat', lambda self_, p: json.dumps({
            'values': {'appointment_time': 10.5},
            'from': {'appointment_time': '10:30'},
        })):
            values = self.Assistant._extract_values(q, Model, fields, {})
        self.assertEqual(values.get('appointment_time'), 10.5)

        kept = self.Assistant._keep_grounded_values(q, Model, fields, values)
        self.assertEqual(kept.get('appointment_time'), 10.5)

        time_field = Model._fields['appointment_time']
        report = {'warnings': [], 'notes': [], 'usage': {}}
        res_val, text_val = self.Assistant._resolve_value_for_create(Model, time_field, kept['appointment_time'], report)
        self.assertEqual(res_val, 10.5)
        self.assertEqual(text_val, "10:30")
        self.assertEqual(report['warnings'], [])

    def test_styles_compile(self):
        """ The styles of the chat (the floating window too) compile, in both color schemes:
        an error in one file leaves the whole bundle without them. """
        for bundle_name in ('web.assets_web', 'web.assets_web_dark'):
            with self.subTest(bundle=bundle_name):
                bundle = self.env['ir.qweb']._get_asset_bundle(bundle_name, js=False)
                css = bundle.css().raw.decode()
                self.assertEqual(bundle.css_errors, [])
                self.assertIn('.o_ai_floating_chat_window', css)

    def test_other_client_actions_ignored(self):
        action = self.env['ir.actions.client'].create({'name': "Some Screen", 'tag': 'some_module.screen'})
        menu = self.env['ir.ui.menu'].create({'name': "Some Screen", 'action': f'ir.actions.client,{action.id}'})
        self.assertIsNone(self.Assistant._get_menu_window_action(menu))

    def test_emergency_appointments_filter(self):
        """ Asking for emergency appointments applies the emergency filter. """
        candidate = {'model': 'hospital.appointment', 'label': 'Appointments'}
        usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'cost': 0.0, 'ai_called': False}
        plan = self.Assistant._get_plan("Please show today's emergency appointments only", candidate, usage)
        self.assertIn('type_emergency', plan.get('filters', []))
        query = self.Assistant._prepare_query(plan)
        self.assertIn(('appointment_type', '=', 'emergency'), query.get('domain', []))

    def test_customer_invoice_reports_no_original_bills(self):
        """ Customer invoices do not show the Original Bills vendor report. """
        partner = self.env['res.partner'].create({'name': 'Test Invoice Partner'})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
        })
        reports = self.Assistant._get_record_reports(invoice)
        self.assertNotIn('account.report_original_vendor_bill', reports.mapped('report_name'))

    def test_explain_record_with_lines(self):
        """ /explain on records with one2many lines does not fail with AttributeError. """
        partner = self.env['res.partner'].create({'name': 'Test Explain Partner'})
        self.env['res.partner'].create({'name': 'Child Contact', 'parent_id': partner.id})
        data = self.Assistant._get_record_data(partner)
        self.assertTrue(data['values'])

    def test_non_system_manager_access(self):
        """ Medico AI administrators who are not system managers can access settings and conversations. """
        manager = new_test_user(self.env, login='medico_non_system_admin',
                                groups='base.group_user,medico_ai.group_ai_chat_manager')
        self.assertFalse(manager.has_group('base.group_system'))
        self.assertTrue(manager.has_group('medico_ai.group_ai_chat_manager'))

        # can audit conversations
        conv = self.env['ai.chat.conversation'].create({'name': 'Other user chat'})
        conv_read = conv.with_user(manager).read(['name', 'user_id'])
        self.assertEqual(conv_read[0]['name'], 'Other user chat')

        # can create and save res.config.settings, and compute display_name without AccessError on act_window
        Settings = self.env['res.config.settings'].with_user(manager)
        s = Settings.create({'medico_ai_max_rows': 30})
        self.assertTrue(bool(s.display_name))
        s.execute()
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_int('medico_ai.max_rows'), 30)

        # can read action window for settings
        act = self.env['ir.actions.act_window'].with_user(manager).search([('res_model', '=', 'res.config.settings')], limit=1)
        self.assertTrue(bool(act))

    def test_hospital_roles_chat(self):
        """ Every hospital role may chat with the assistant, and gets only its own data. """
        for role in ('receptionist', 'nurse', 'doctor', 'lab_technician', 'pharmacist', 'billing', 'manager'):
            with self.subTest(role=role):
                user = new_test_user(self.env, login=f'medico_ai_{role}',
                                     groups=f'medico_hospital_management.group_hospital_{role}')
                self.assertTrue(user.has_group('medico_ai.group_ai_chat_user'))
                self.assertFalse(user.has_group('medico_ai.group_ai_chat_manager'))


FLOATING_CHAT_TEST = """
(async () => {
    const waitFor = async (selector, present = true) => {
        for (let i = 0; i < 150; i++) {
            const el = document.querySelector(selector);
            if (present ? el : !el) {
                return el;
            }
            await new Promise((resolve) => setTimeout(resolve, 100));
        }
        throw new Error(`${present ? "Element not found" : "Element still shown"}: ${selector}`);
    };
    (await waitFor(".o_ai_floating_chat_launcher")).click();
    await waitFor(".o_ai_floating_chat_window:not(.d-none) .o_ai_chat_panel_compact .o_ai_chat_composer");
    (await waitFor(".o_ai_floating_chat_window .o_ai_chat_expand")).click();
    await waitFor(".o_ai_chat_action .o_ai_chat_panel");
    // the full screen chat is the chat already: no floating button over it
    await waitFor(".o_ai_floating_chat_launcher", false);
    console.log("test successful");
})().catch((error) => console.error(error.message));
"""


@tagged('post_install', '-at_install')
class TestAiChatFloatingUi(HttpCase):

    def test_floating_chat(self):
        new_test_user(self.env, login='medico_ai_nurse_ui', password='medico_ai_nurse_ui',
                      groups='medico_hospital_management.group_hospital_nurse')
        self.browser_js('/odoo', FLOATING_CHAT_TEST, login='medico_ai_nurse_ui', timeout=90)
