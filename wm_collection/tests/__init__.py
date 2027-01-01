#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################

from . import (
    test_automated_service_trigger,
    test_batched_sorting,
    test_category_batch_creation,
    test_collection_acl_medium_fixes,
    test_collection_critical_fixes,
    test_collection_decisions,
    test_collection_geocoding,
    test_collection_medium_fixes,
    test_end_to_end_scenario,
    test_facility_gate_entry,
    test_facility_gate_entry_setting,
    test_high_risk_regressions,
    test_inspection_lock,
    test_missed_collection_setting,
    test_rbac_remediation,
    test_review_fixes,
    test_route_consolidated_batch,
    test_route_inspection_pass,
    test_route_zones_setting,
    test_scheduled_dates_validation,
    test_sort_wizard_category_input,
    test_ui_tours,
    test_waste_batch,
    test_waste_batch_workflow,
    test_wm_collection_order_line_security,
    test_wm_collection_point_partner,
    test_wm_collection_report,
    test_wm_container_rental_invoice,
    test_wm_driver_shift_auto_creation,
    test_wm_fleet_expiry_report,
    test_wm_lockdown_and_route_exclusion,
    test_wm_maintenance_history_report,
    test_wm_printable_reports,
    test_wm_route_efficiency_report,
    test_wm_route_planning_fixes,
    test_order_coverage,
    test_route_coverage,
    test_misc_coverage,
    test_batch_coverage,
    test_batch_coverage_container,
    test_gate_coverage,
    test_role_record_rules,
    test_audit_regressions,
)
from . import test_sample_data  # noqa: F401
