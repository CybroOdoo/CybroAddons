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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
{
    'name': 'Odoo 20 Accounting for Community : Dynamic Financial Report, PDC, Assets, Bank Reconciliation, Lock Dates',
    'version': '20.0.4.0.0',
    'category': 'Accounting',
    'live_test_url': 'https://kit.easyinstance.com',
    'summary': """Odoo20 Accounting, Dynamic Reports, Odoo20 Financial Reports, Accounting Kit, Accounting for community, odoo accounting, accounting reports for community, community accounting, odoo20 account reports, odoo20, accounting""",
    'description': """ 
      Full Accounting Kit for Odoo 20 Community
      =========================================
      Restores full accounting capabilities to Odoo 20 Community Edition.
        * Financial Reports - Profit and Loss, Balance Sheet, General Ledger,
          Trial Balance, Partner Ledger, Aged Receivable, Aged Payable,
          Cash Flow Statement, Tax Report, Journal Audit, Day/Cash/Bank Book as
          interactive screens (filters, comparison, drill-down, saved filters,
          PDF and XLSX export).
        * Asset Management - asset creation, depreciation schedules and disposal.
        * Budget Management - budgets per analytic account and period.
        * Bank statement import and bank reconciliation.
        * PDC (Post-Dated Cheque) management.
        * Customer follow-ups and recurring payments, odoo20 accounting, odoo20 assets, odoo20 pdc, odoo20 full accounting.
    """,
    'author': 'Cybrosys Techno Solutions',
    'company': 'Cybrosys Techno Solutions',
    'maintainer': 'Cybrosys Techno Solutions',
    'website': "https://www.cybrosys.com",
    'depends': ['account', 'sale', 'account_check_printing', 'analytic',
                'base_account_budget', 'contacts'],
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        # first: the contact form of older versions refers to removed methods
        'views/res_partner_views.xml',
        'data/account_financial_report_data.xml',
        'data/cash_flow_data.xml',
        'data/mail_template_followup.xml',
        'data/mail_template_balance_statement.xml',
        'data/asset_upgrade.xml',
        'data/cheque_design_data.xml',
        'data/followup_template_refresh.xml',
        'data/followup_cron.xml',
        'data/bank_auto_reconcile_cron.xml',
        'data/account_bulk_payment_data.xml',
        'data/account_recurring_invoice_data.xml',
        'data/multiple_invoice_data.xml',
        'data/recurring_entry_cron.xml',
        'data/account_asset_cron.xml',
        'data/cheque_reminder_cron.xml',
        'data/account_pdc_data.xml',
        'views/reports_config_view.xml',
        'views/accounting_menu.xml',
        'views/credit_limit_view.xml',
        'views/account_configuration.xml',
        'views/res_config_settings_views.xml',
        'views/account_followup.xml',
        'views/followup_line_views.xml',
        'views/followup_report.xml',
        'views/collection_analysis_views.xml',
        'views/cheque_design_views.xml',
        'wizard/followup_dispatch_views.xml',
        'wizard/balance_statement_mailing_views.xml',
        'wizard/asset_depreciation_confirmation_views.xml',
        'wizard/asset_modify_views.xml',
        'wizard/asset_disposal_views.xml',
        'wizard/asset_revaluation_views.xml',
        'wizard/account_fx_revaluation_views.xml',
        'views/account_asset_asset_views.xml',
        'views/account_asset_category_views.xml',
        'views/account_move_views.xml',
        'views/product_views.xml',
        'views/multiple_invoice_layout_view.xml',
        'views/multiple_invoice_form.xml',
        'views/account_journal_views.xml',
        'views/kit_statement_import_map_views.xml',
        'report/dynamic_report_templates.xml',
        'views/dynamic_report_views.xml',
        'report/account_asset_report_views.xml',
        'report/multiple_invoice_layouts.xml',
        'report/multiple_invoice_report_template.xml',
        'report/followup_report_templates.xml',
        'report/bulk_payment_report_templates.xml',
        'report/journal_entry_report.xml',
        'report/cheque_design_templates.xml',
        'views/account_recurring_payments_view.xml',
        'views/account_bank_statement_views.xml',
        'views/account_bank_statement_line_views.xml',
        'views/bank_reconciliation_views.xml',
        'views/account_payment_view.xml',
        'views/cheque_register_views.xml',
        'views/account_bulk_payment_views.xml',
        'views/account_recurring_invoice_views.xml',
        'wizard/account_lock_date_views.xml',
        'views/account_lock_exception_views.xml',
        'views/kit_fiscal_year_views.xml',
        'wizard/kit_year_closing_views.xml',
        'views/kit_period_closing_views.xml',
        'views/account_tax_period_views.xml',
        'views/account_cash_plan_line_views.xml',
        'views/budget_budget_views.xml',
        'wizard/import_bank_statement_views.xml',
        'views/menu_structure_views.xml',
        'views/accounting_lists_views.xml',
        'views/review_views.xml',
        'views/followup_collection_views.xml',
        'report/statements_pack_templates.xml',
        'views/statements_pack_views.xml',
        'data/statements_pack_layout_data.xml',
    ],
    'external_dependencies': {
            'python': ['openpyxl', 'ofxparse', 'qifparse', 'xlsxwriter']
        },
    'assets': {
        'web.assets_backend': [
            'base_accounting_kit/static/src/dynamic_report/dynamic_report.scss',
            'base_accounting_kit/static/src/dynamic_report/dynamic_report.js',
            'base_accounting_kit/static/src/dynamic_report/dynamic_report.xml',
            'base_accounting_kit/static/src/bank_reconciliation/bank_reconciliation.scss',
            'base_accounting_kit/static/src/bank_reconciliation/bank_reconciliation.js',
            'base_accounting_kit/static/src/bank_reconciliation/bank_reconciliation.xml',
            'base_accounting_kit/static/src/js/action_manager.js',
            'base_accounting_kit/static/src/review_overview/review_overview.scss',
            'base_accounting_kit/static/src/review_overview/review_overview.js',
            'base_accounting_kit/static/src/review_overview/review_overview.xml',
            'base_accounting_kit/static/src/collections_dashboard/collections_dashboard.scss',
            'base_accounting_kit/static/src/collections_dashboard/collections_dashboard.js',
            'base_accounting_kit/static/src/collections_dashboard/collections_dashboard.xml',
        ]
    },
    'license': 'LGPL-3',
    'images': ['static/description/banner.gif'],
    'installable': True,
    'auto_install': False,
    'application': True,
}

