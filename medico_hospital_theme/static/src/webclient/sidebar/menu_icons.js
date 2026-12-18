/*
 * Icons for sidebar menu items.
 *
 * ir.ui.menu only carries a web_icon for root (app) menus - submenus have no
 * icon at all, which makes the collapsed sidebar rail unreadable if it can
 * only fall back to initial letters. This module maps menus to Font Awesome
 * (4.7, bundled with web) classes in two tiers:
 *
 *  1. MENU_ICONS_BY_XMLID: exact per-menu icons for the apps this theme is
 *     built around (medico_hospital_management). Keyed by the menu's full xmlid as
 *     exposed by menuService (module.xml_id).
 *  2. MENU_ICONS_BY_KEYWORD: ordered (regex, icon) fallbacks matched against
 *     the menu's display name, so menus from any other installed app still
 *     get a sensible icon. First match wins - keep specific words before
 *     generic ones (e.g. "prescription" before "report").
 *
 * Returns null when nothing matches; the template then renders a generic
 * placeholder (expanded) / the initial letter (collapsed).
 */

export const MENU_ICONS_BY_XMLID = {
    // medico_hospital_management
    "medico_hospital_management.menu_hospital_personal_dashboard": "badge",
    "medico_hospital_management.menu_hospital_dashboard": "speed",
    "medico_hospital_management.menu_hospital_dashboard_patients": "pie_chart",
    "medico_hospital_management.menu_hospital_dashboard_doctors": "area_chart",
    "medico_hospital_management.menu_hospital_dashboard_appointments": "show_chart",
    "medico_hospital_management.menu_hospital_patient_list": "group",
    "medico_hospital_management.menu_hospital_appointment_list": "event_available",
    "medico_hospital_management.menu_hospital_online_consultation": "videocam",
    "medico_hospital_management.menu_hospital_book_appointment": "calendar_add_on",
    "medico_hospital_management.menu_hospital_consultation": "edit_square",
    "medico_hospital_management.menu_hospital_opd": "stethoscope",
    "medico_hospital_management.menu_hospital_ipd": "bed",
    "medico_hospital_management.menu_hospital_prescription": "article",
    "medico_hospital_management.menu_hospital_ward": "local_hospital",
    "medico_hospital_management.menu_hospital_lab_request": "science",
    "medico_hospital_management.menu_hospital_lab_result": "science",
    "medico_hospital_management.menu_hospital_lab_test_type": "list_alt",
    "medico_hospital_management.menu_hospital_pharmacy_prescriptions": "medical_services",
    "medico_hospital_management.menu_hospital_opd_billing": "credit_card",
    "medico_hospital_management.menu_hospital_ipd_billing": "payments",
    "medico_hospital_management.menu_hospital_lab_billing": "article",
    "medico_hospital_management.menu_hospital_pharmacy_billing": "shopping_basket",
    "medico_hospital_management.menu_hospital_insurance": "security",
    "medico_hospital_management.menu_hospital_report_wizard": "bar_chart",
    "medico_hospital_management.menu_hospital_report_billing": "payments",
    "medico_hospital_management.menu_hospital_report_opd": "group",
    "medico_hospital_management.menu_hospital_report_ipd": "bed",
    "medico_hospital_management.menu_hospital_report_lab": "science",
    "medico_hospital_management.menu_hospital_doctor": "medical_services",
    // One menu per hospital role, all opening the staff board.
    "medico_hospital_management.menu_hospital_staff": "group",
    "medico_hospital_management.menu_hospital_staff_nurse": "local_hospital",
    "medico_hospital_management.menu_hospital_staff_receptionist": "contact_page",
    "medico_hospital_management.menu_hospital_staff_lab_technician": "science",
    "medico_hospital_management.menu_hospital_staff_pharmacist": "medical_services",
    "medico_hospital_management.menu_hospital_staff_billing": "payments",
    "medico_hospital_management.menu_hospital_staff_manager": "badge",
    "medico_hospital_management.menu_hospital_specialization": "school",
    "medico_hospital_management.menu_hospital_department": "business",

    // medico_ot_management (Operation Theatre)
    "medico_ot_management.menu_hospital_surgery_schedule": "calendar_today",
    "medico_ot_management.menu_hospital_surgery_all": "medical_services",
    "medico_ot_management.menu_hospital_ot_room": "grid_view",
    "medico_ot_management.menu_hospital_ot_config_procedures": "assignment",
    "medico_ot_management.menu_hospital_ot_billing": "payments",

    // medico_cleaning_maintenance (Facility & Housekeeping / Cleaning & Maintenance)
    "medico_cleaning_maintenance.menu_hospital_cleaning_board": "build",
    "medico_cleaning_maintenance.menu_hospital_cleaning_schedules": "calendar_today",
    "medico_cleaning_maintenance.menu_hospital_config_housekeeping_staff": "badge",
    "medico_cleaning_maintenance.menu_hospital_config_biomedical_staff": "badge",
    "medico_cleaning_maintenance.menu_hospital_config_checklists": "checklist",
    "medico_cleaning_maintenance.menu_hospital_config_cleaning_categories": "sell",
    "medico_cleaning_maintenance.menu_hospital_config_rooms": "home",
    "medico_cleaning_maintenance.menu_hospital_config_teams": "group",
    "medico_cleaning_maintenance.menu_hospital_config_shifts": "schedule",

    // medico_ipd_management (Dietary & Kitchen, Visitors & Attendants, IPD & Clinical Rounds, Rooms)
    "medico_ipd_management.menu_kitchen_production_dashboard": "local_shipping",
    "medico_ipd_management.menu_patient_diet_orders": "restaurant",
    "medico_ipd_management.menu_hospital_ipd_diet_plan": "bed",
    "medico_ipd_management.menu_hospital_config_dietitian": "badge",
    "medico_ipd_management.menu_hospital_config_kitchen_staff": "badge",
    "medico_ipd_management.menu_hospital_patient_visitors": "badge",
    "medico_ipd_management.menu_hospital_round_type": "medical_services",
    "medico_ipd_management.menu_hospital_symptom_catalog": "list_alt",
    "medico_ipd_management.menu_hospital_exam_templates": "description",
    "medico_ipd_management.menu_hospital_soap_templates": "description",
    "medico_ipd_management.menu_hospital_pain_location": "location_on",
    "medico_ipd_management.menu_hospital_diet_template": "description",
    "medico_ipd_management.menu_hospital_diet_meal_slot": "schedule",
    "medico_ipd_management.menu_hospital_diet_food_item": "restaurant",
    "medico_ipd_management.menu_hospital_diet_billing_policy": "payments",
    "medico_ipd_management.menu_hospital_visitor_policy": "assignment",
    "medico_ipd_management.menu_hospital_ward_rooms": "grid_view",
    "medico_ipd_management.menu_hospital_config_room_types": "sell",

    // medico_radiology_management
    "medico_radiology_management.menu_hospital_radiology_all": "image",
    "medico_radiology_management.menu_hospital_config_radiology_investigation": "list_alt",
    "medico_radiology_management.menu_hospital_config_radiology_modality": "view_module",
    "medico_radiology_management.menu_hospital_config_radiographer_staff": "badge",
    "medico_radiology_management.menu_hospital_radiology_billing": "payments",

    // medico_blood_bank
    "medico_blood_bank.menu_bb_donors": "person",
    "medico_blood_bank.menu_bb_camps": "event_available",
    "medico_blood_bank.menu_bb_collections": "water_drop",
    "medico_blood_bank.menu_bb_requisitions": "assignment",
    "medico_blood_bank.menu_bb_crossmatch_queue": "swap_horiz",
    "medico_blood_bank.menu_bb_transfusions": "bed",
    "medico_blood_bank.menu_bb_available_stock": "archive",
    "medico_blood_bank.menu_bb_deferral_reasons": "event_busy",
    "medico_blood_bank.menu_hospital_blood_bank_billing": "payments",

    // medico_ai
    "medico_ai.ai_chat_menu_chat": "forum",
    "medico_ai.ai_chat_menu_settings": "settings",
    "medico_ai.ai_chat_menu_conversations": "history",
};

export const MENU_ICONS_BY_KEYWORD = [
    [/dashboard|overview/i, "speed"],
    [/prescription/i, "article"],
    [/pharmac|medicine|drug/i, "medical_services"],
    [/lab\b|laborator|test|screening/i, "science"],
    [/doctor|physician|nurse|surger/i, "medical_services"],
    [/patient/i, "group"],
    [/appointment|schedule|calendar|meal\s*slot/i, "calendar_today"],
    [/ward|bed|admission|ipd/i, "bed"],
    [/consult|opd|symptom/i, "stethoscope"],
    [/insurance/i, "security"],
    [/bill|invoice|payment|fee/i, "payments"],
    [/report|analysis|analytic|statistic/i, "bar_chart"],
    [/setting|configuration|config|parameter/i, "settings"],
    [/employee|staff|hr\b|dietitian|technician/i, "badge"],
    [/visitor|attendant|guest/i, "badge"],
    [/clean|housekeep|sanit/i, "build"],
    [/diet|kitchen|meal|food/i, "restaurant"],
    [/pain|location/i, "location_on"],
    [/room|area|theatre/i, "grid_view"],
    [/procedure|polic|requisition/i, "assignment"],
    [/radiolog|imaging|modalit/i, "image"],
    [/ambulance|transport/i, "local_shipping"],
    [/blood|donor|collection/i, "water_drop"],
    [/disposal|expir/i, "delete"],
    [/contact|customer|vendor|partner/i, "contact_page"],
    [/compan(y|ies)|department|branch/i, "business"],
    [/product|item|article/i, "deployed_code"],
    [/order|purchase|sale/i, "shopping_cart"],
    [/stock|inventory|warehouse/i, "archive"],
    [/deliver|shipping|transfer/i, "local_shipping"],
    [/project|task|activit|checklist/i, "checklist"],
    [/ticket|helpdesk|issue/i, "confirmation_number"],
    [/mail|message|email/i, "mail"],
    [/chat|conversation/i, "forum"],
    [/lead|opportunit|pipeline/i, "star"],
    [/tag|categor|type|specializ|group|team/i, "sell"],
    [/template/i, "description"],
    [/user|access|role/i, "person"],
];

/**
 * @param {{ xmlid?: string, name?: string }} menu a menuService menu record
 * @returns {string|null} a "fa-*" class, or null if nothing fits
 */
export function getMenuIcon(menu) {
    if (!menu) {
        return null;
    }
    if (menu.xmlid && MENU_ICONS_BY_XMLID[menu.xmlid]) {
        return MENU_ICONS_BY_XMLID[menu.xmlid];
    }
    const name = menu.name || "";
    for (const [pattern, icon] of MENU_ICONS_BY_KEYWORD) {
        if (pattern.test(name)) {
            return icon;
        }
    }
    return null;
}
