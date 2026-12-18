/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { localization } from "@web/core/l10n/localization";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";

// Group xmlids used to scope tiles. Each tile's ``groups`` mirrors the
// ``groups`` of its menuitem in views/hospital_menu.xml (including the parent
// menu's), so a role only sees shortcuts to screens it can reach from the
// menu. Manager implies every role except Receptionist.
const RECEPTIONIST = "medico_hospital_management.group_hospital_receptionist";
const NURSE = "medico_hospital_management.group_hospital_nurse";
const DOCTOR = "medico_hospital_management.group_hospital_doctor";
const LAB_TECH = "medico_hospital_management.group_hospital_lab_technician";
const PHARMACIST = "medico_hospital_management.group_hospital_pharmacist";
const BILLING = "medico_hospital_management.group_hospital_billing";
const MANAGER = "medico_hospital_management.group_hospital_manager";

const PATIENT_DESK = [RECEPTIONIST, DOCTOR, NURSE, MANAGER];
const CLINICAL = [DOCTOR, NURSE];
const LAB = [LAB_TECH, DOCTOR];

/**
 * Pure navigation shortcut screen - NOT a KPI/analytics dashboard (that's
 * hospital_dashboard). Every tile just opens an existing native or board
 * action by xmlid via the action service, so this component needs no ORM
 * calls: it's a static launcher with a client-side search on top.
 *
 * Tiles without ``groups`` are shown to everyone who can open this screen.
 *
 * @type {{ id: string, title: string, tiles: { label: string, desc: string, icon: string, xmlid: string, groups?: string[], keywords?: string }[] }[]}
 */
const SECTIONS = [
    {
        id: "dashboards",
        title: _t("Dashboards"),
        tiles: [
            { label: _t("My Dashboard"), desc: _t("Your work, by role"), icon: "badge", xmlid: "medico_hospital_management.caction_hospital_personal_dashboard", keywords: "personal dashboard me my role mine today" },
            { label: _t("Overview"), desc: _t("Hospital-wide KPIs & trends"), icon: "speed", xmlid: "medico_hospital_management.caction_hospital_dashboard", groups: [MANAGER], keywords: "dashboard analytics kpi charts stats" },
            { label: _t("Patients Dashboard"), desc: _t("Registrations, demographics, visits"), icon: "pie_chart", xmlid: "medico_hospital_management.caction_hospital_dashboard_patients", groups: [MANAGER], keywords: "dashboard analytics demographics age gender" },
            { label: _t("Doctors Dashboard"), desc: _t("Workload, outcomes, fees"), icon: "area_chart", xmlid: "medico_hospital_management.caction_hospital_dashboard_doctors", groups: [MANAGER], keywords: "dashboard analytics workload leaderboard" },
            { label: _t("Appointments Dashboard"), desc: _t("Volume, status, timing"), icon: "show_chart", xmlid: "medico_hospital_management.caction_hospital_dashboard_appointments", groups: [MANAGER], keywords: "dashboard analytics schedule bookings" },
        ],
    },
    {
        id: "patients",
        title: _t("Patient Care"),
        tiles: [
            { label: _t("All Patients"), desc: _t("Search & manage records"), icon: "group", xmlid: "medico_hospital_management.caction_hospital_patient_board", groups: PATIENT_DESK, keywords: "registration demographics history" },
            { label: _t("Book Appointment"), desc: _t("Schedule a new visit"), icon: "calendar_add_on", xmlid: "medico_hospital_management.action_appointment_booking", groups: [RECEPTIONIST, MANAGER], keywords: "new booking slot" },
            { label: _t("Appointments"), desc: _t("Today's schedule"), icon: "event_available", xmlid: "medico_hospital_management.caction_hospital_appointment_board", groups: PATIENT_DESK, keywords: "calendar visits queue" },
            { label: _t("Online Consultations"), desc: _t("Video calls with patients"), icon: "videocam", xmlid: "medico_hospital_management.action_hospital_online_consultation", groups: [DOCTOR], keywords: "video call telemedicine remote virtual meeting online" },
        ],
    },
    {
        id: "clinical",
        title: _t("Clinical"),
        tiles: [
            { label: _t("OPD Consultations"), desc: _t("Outpatient visits & vitals"), icon: "stethoscope", xmlid: "medico_hospital_management.caction_hospital_opd_board", groups: CLINICAL, keywords: "outpatient consult doctor visit" },
            { label: _t("IPD Admissions"), desc: _t("Inpatient stays & discharge"), icon: "bed", xmlid: "medico_hospital_management.caction_hospital_ipd_board", groups: CLINICAL, keywords: "inpatient admit admission ward stay" },
            { label: _t("Prescriptions"), desc: _t("Medicines & dispensing"), icon: "medical_services", xmlid: "medico_hospital_management.caction_hospital_prescription_board", groups: [...CLINICAL, PHARMACIST], keywords: "medicine drugs rx pharmacy dispense" },
        ],
    },
    {
        id: "wards",
        title: _t("Ward Management"),
        tiles: [
            { label: _t("Wards & Beds"), desc: _t("Occupancy & bed status"), icon: "view_module", xmlid: "medico_hospital_management.caction_hospital_ward_board", groups: [NURSE, MANAGER], keywords: "room occupancy vacancy" },
        ],
    },
    {
        id: "lab",
        title: _t("Laboratory"),
        tiles: [
            { label: _t("Lab Requests"), desc: _t("Sample tracking & results"), icon: "science", xmlid: "medico_hospital_management.caction_hospital_lab_board", groups: LAB, keywords: "test sample result pathology" },
            { label: _t("Test Types"), desc: _t("Configured lab tests"), icon: "list_alt", xmlid: "medico_hospital_management.caction_hospital_lab_test_type_board", groups: LAB, keywords: "catalogue catalog" },
        ],
    },
    {
        id: "billing",
        title: _t("Billing"),
        tiles: [
            { label: _t("OPD Invoices"), desc: _t("Outpatient invoices"), icon: "article", xmlid: "medico_hospital_management.caction_hospital_billing_opd", groups: [BILLING], keywords: "bill invoice payment outpatient" },
            { label: _t("IPD Invoices"), desc: _t("Inpatient invoices"), icon: "article", xmlid: "medico_hospital_management.caction_hospital_billing_ipd", groups: [BILLING], keywords: "bill invoice payment inpatient" },
            { label: _t("Lab Invoices"), desc: _t("Laboratory invoices"), icon: "article", xmlid: "medico_hospital_management.caction_hospital_billing_lab", groups: [BILLING], keywords: "bill invoice payment laboratory" },
            { label: _t("Pharmacy Invoices"), desc: _t("Pharmacy invoices"), icon: "article", xmlid: "medico_hospital_management.caction_hospital_billing_pharmacy", groups: [BILLING], keywords: "bill invoice payment medicine" },
            { label: _t("Insurance Companies"), desc: _t("Coverage & policies"), icon: "security", xmlid: "medico_hospital_management.caction_hospital_insurance_board", groups: [MANAGER], keywords: "insurer policy claim tpa" },
        ],
    },
    {
        id: "admin",
        title: _t("Reports & Configuration"),
        tiles: [
            { label: _t("Billing Report"), desc: _t("Revenue drill-down"), icon: "bar_chart", xmlid: "medico_hospital_management.caction_hospital_report_billing", groups: [MANAGER, "base.group_system"], keywords: "analytics statistics print pdf xlsx revenue" },
            { label: _t("OPD Report"), desc: _t("Visits drill-down"), icon: "bar_chart", xmlid: "medico_hospital_management.caction_hospital_report_opd", groups: [MANAGER, "base.group_system"], keywords: "analytics statistics print pdf xlsx consultation" },
            { label: _t("IPD Report"), desc: _t("Admissions drill-down"), icon: "bar_chart", xmlid: "medico_hospital_management.caction_hospital_report_ipd", groups: [MANAGER, "base.group_system"], keywords: "analytics statistics print pdf xlsx admission discharge" },
            { label: _t("Lab Report"), desc: _t("Lab tests drill-down"), icon: "bar_chart", xmlid: "medico_hospital_management.caction_hospital_report_lab", groups: [MANAGER, "base.group_system"], keywords: "analytics statistics print pdf xlsx laboratory" },
            { label: _t("Doctors"), desc: _t("Staff directory"), icon: "medical_services", xmlid: "medico_hospital_management.caction_hospital_doctor_board", groups: [MANAGER], keywords: "physician staff consultant" },
            { label: _t("Specializations"), desc: _t("Medical departments"), icon: "account_tree", xmlid: "medico_hospital_management.caction_hospital_specialization_board", groups: [MANAGER], keywords: "department speciality specialty" },
        ],
    },
];

/** Splits a query into lowercase tokens; every token must match somewhere. */
function tokenize(query) {
    return query.toLowerCase().split(/\s+/).filter(Boolean);
}

export class QuickAccessBoard extends Component {
    static template = "medico_hospital_management.QuickAccessBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.action = usePlugin(ActionPlugin);
        this.sections = [];
        onWillStart(async () => {
            this.sections = await this.loadAllowedSections();
        });
        this.bodyRef = signal.ref();
        this.state = proxy({
            query: "",   // what the user has typed since opening the page
            active: 0,   // index into visibleTiles of the highlighted tile
        });

        // Type-to-filter without an input: any printable key typed while this
        // page is open (and no field/dialog has focus) extends the query.
        this.onDocumentKeydown = (ev) => {
            if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
            const t = ev.target;
            if (t && t.closest && t.closest("input, textarea, select, [contenteditable='true'], .modal, .o_command_palette, .o-dropdown--menu")) return;
            if (ev.key === "Escape") {
                if (this.state.query) { ev.preventDefault(); this.clearQuery(); }
                return;
            }
            if (ev.key === "Backspace") {
                if (this.state.query) { ev.preventDefault(); this.state.query = this.state.query.slice(0, -1); this.state.active = 0; }
                return;
            }
            if (ev.key === "Enter") {
                const tile = this.visibleTiles[this.state.active];
                if (tile) { ev.preventDefault(); this.openTile(tile); }
                return;
            }
            if (ev.key === "ArrowRight" || ev.key === "ArrowDown" || ev.key === "ArrowLeft" || ev.key === "ArrowUp") {
                const n = this.visibleTiles.length;
                if (!n) return;
                ev.preventDefault();
                // The grid flows right-to-left in RTL languages, so the
                // horizontal arrows swap meaning there.
                const forward = localization.direction === "rtl" ? "ArrowLeft" : "ArrowRight";
                const backward = localization.direction === "rtl" ? "ArrowRight" : "ArrowLeft";
                const step = ev.key === forward ? 1 : ev.key === backward ? -1 : ev.key === "ArrowDown" ? this.columns : -this.columns;
                this.state.active = (this.state.active + step + n * 10) % n;
                this.scrollActiveIntoView();
                return;
            }
            if (ev.key.length === 1) {              // printable character (incl. space)
                if (ev.key === " " && !this.state.query) return;
                ev.preventDefault();
                this.state.query += ev.key;
                this.state.active = 0;
            }
        };
        onMounted(() => document.addEventListener("keydown", this.onDocumentKeydown));
        onWillUnmount(() => document.removeEventListener("keydown", this.onDocumentKeydown));
    }

    /** SECTIONS reduced to the tiles the current user's groups allow; empty sections dropped. */
    async loadAllowedSections() {
        const groups = [...new Set(SECTIONS.flatMap((s) => s.tiles.flatMap((t) => t.groups || [])))];
        const flags = await Promise.all(groups.map((g) => user.hasGroup(g).catch(() => false)));
        const allowed = new Set(groups.filter((g, i) => flags[i]));
        return SECTIONS
            .map((section) => ({
                ...section,
                tiles: section.tiles.filter((t) => !t.groups || t.groups.some((g) => allowed.has(g))),
            }))
            .filter((section) => section.tiles.length);
    }

    // ── Derived ───────────────────────────────────────────────────────── //

    get isFiltering() {
        return this.state.query.trim().length > 0;
    }

    /** Tiles matching the typed query, in section order, decorated with a flat index. */
    get visibleTiles() {
        const tokens = tokenize(this.state.query);
        let index = 0;
        const out = [];
        for (const section of this.sections) {
            for (const tile of section.tiles) {
                if (!tokens.length || this.matches(tile, section, tokens)) {
                    out.push({ ...tile, index: index++ });
                }
            }
        }
        return out;
    }

    /** Current number of grid columns (for ↑/↓ moves); read from the DOM. */
    get columns() {
        const grid = this.bodyRef() && this.bodyRef().querySelector(".hms-qa-apps");
        if (!grid) return 6;
        const cols = getComputedStyle(grid).gridTemplateColumns.split(" ").filter(Boolean).length;
        return cols || 6;
    }

    matches(tile, section, tokens) {
        const haystack = `${tile.label} ${tile.desc} ${tile.keywords || ""} ${section.title}`.toLowerCase();
        return tokens.every((tok) => haystack.includes(tok));
    }

    /** [{ t, hit }] parts so the label can <mark> the matched characters. */
    highlight(text) {
        // Tile labels are lazy _t() strings: index the translated value, not the source.
        text = String(text);
        const tokens = tokenize(this.state.query);
        if (!tokens.length) return [{ t: text, hit: false }];
        const lower = text.toLowerCase();
        const hits = new Array(text.length).fill(false);
        for (const tok of tokens) {
            let from = 0, at;
            while ((at = lower.indexOf(tok, from)) !== -1) { hits.fill(true, at, at + tok.length); from = at + tok.length; }
        }
        const parts = [];
        for (let i = 0; i < text.length; i++) {
            const last = parts[parts.length - 1];
            if (last && last.hit === hits[i]) last.t += text[i];
            else parts.push({ t: text[i], hit: hits[i] });
        }
        return parts;
    }

    // ── Handlers ──────────────────────────────────────────────────────── //

    clearQuery() {
        this.state.query = "";
        this.state.active = 0;
    }

    setActive(index) {
        this.state.active = index;
    }

    scrollActiveIntoView() {
        requestAnimationFrame(() => {
            this.bodyRef()?.querySelector(".hms-qa-app-active")?.scrollIntoView({ block: "nearest" });
        });
    }

    /** @param {{ xmlid: string }} tile */
    openTile(tile) {
        this.action.doAction(tile.xmlid);
    }
}

registry.category("actions").add("medico_hospital_management.QuickAccessBoard", QuickAccessBoard);
