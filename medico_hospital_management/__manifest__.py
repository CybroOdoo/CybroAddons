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
{
    'name': 'Hospital Management System',
    'version': '20.0.1.0.0',
    'category': 'Healthcare',
    'summary': 'Complete Hospital Management System for Odoo 20',
    'description': """
Hospital Management System
==========================
A comprehensive hospital management platform covering:
- Patient Registration & Management
- Doctor & Staff Management
- Appointment Scheduling
- Outpatient (OPD) Consultations
- Inpatient (IPD) Admissions & Discharges
- Ward & Bed Management
- Pharmacy & Prescription Management
- Laboratory Test Management
- Billing (customer invoices) & Insurance Management
- Reporting & Analytics
    """,
    'author': 'Cybrosys Techno Solutions',
    'website': 'https://www.cybrosys.com',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'mail',
        'hr',
        'account',
        'product',
        'stock',
        'portal',
        'medico_hospital_theme',
    ],
    'data': [
        # Security — load groups before access rules
        'security/hospital_security.xml',
        'security/ir.access.csv',
        # Master data & sequences
        'data/hospital_sequences.xml',
        'data/hospital_departments.xml',
        'data/hospital_specializations.xml',
        'data/hospital_lab_test_types.xml',
        'data/hospital_insurance_companies.xml',
        'data/hospital_online_consultation_mail_template.xml',
        # Views
        'views/hospital_patient_views.xml',
        'views/hospital_patient_referral_views.xml',
        'views/hospital_specialization_views.xml',
        'views/hr_employee_views.xml',
        'views/hospital_appointment_views.xml',
        'views/hospital_ward_views.xml',
        'views/hospital_opd_views.xml',
        'views/hospital_ipd_views.xml',
        'views/hospital_pharmacy_views.xml',
        'views/hospital_lab_views.xml',
        'views/hospital_insurance_views.xml',
        'views/account_move_views.xml',
        'views/hospital_online_consultation_views.xml',
        'views/stock_picking_views.xml',
        # Dashboard / board actions — referenced by menuitems in
        # hospital_menu.xml below
        'views/hospital_dashboard_action.xml',
        'views/hospital_quick_access_action.xml',
        'views/hospital_patient_board_action.xml',
        'views/hospital_appointment_board_action.xml',
        'views/hospital_opd_board_action.xml',
        'views/hospital_ipd_board_action.xml',
        'views/hospital_ward_board_action.xml',
        'views/hospital_billing_board_action.xml',
        'views/hospital_lab_board_action.xml',
        'views/hospital_prescription_board_action.xml',
        'views/hospital_doctor_board_action.xml',
        'views/hospital_staff_board_action.xml',
        'views/hospital_specialization_board_action.xml',
        'views/hospital_lab_test_type_board_action.xml',
        'views/hospital_insurance_board_action.xml',
        'views/hospital_report_action.xml',
        # Menus — must load after the actions/views above (which they point
        # to) and before hospital_appointment_booking_action.xml below
        # (which parents a menuitem off menu_hospital_patients)
        'views/hospital_menu.xml',
        'views/hospital_appointment_booking_action.xml',
        # Reports
        'report/hospital_report_templates.xml',
        'report/hospital_report_summary_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'medico_hospital_management/static/src/**/*.js',
            'medico_hospital_management/static/src/**/*.xml',
            'medico_hospital_management/static/src/**/*.scss',
            # Exclude dark overrides from the light-mode bundle
            ('remove', 'medico_hospital_management/static/src/**/*.dark.scss'),
        ],
        'web.assets_web_dark': [
            'medico_hospital_management/static/src/**/*.dark.scss',
        ],
    },
    'demo': [
        'demo/hospital_demo_wards.xml',
        'demo/hospital_demo_staff.xml',
        'demo/hospital_demo_doctors.xml',
        'demo/hospital_demo_patients.xml',
        'demo/hospital_demo_medicines.xml',
        'demo/hospital_demo_appointments.xml',
        'demo/hospital_demo_opd.xml',
        'demo/hospital_demo_ipd.xml',
        'demo/hospital_demo_prescriptions.xml',
        'demo/hospital_demo_lab.xml',
        'demo/hospital_demo_billing.xml',
        'demo/hospital_demo_online_consultations.xml',
    ],
    'images': ['static/description/banner.jpg'],
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',


    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
}