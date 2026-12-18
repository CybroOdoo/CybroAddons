/** @odoo-module **/

/**
 * Staff: the shared list page (DESIGN.md "List pages", scss/list_board.scss)
 * over every employee holding a hospital role - there is no separate model
 * for any role, so this is hr.employee filtered on hospital_role.
 *
 * The menu offers one entry per role (Nurses, Receptionists, Lab
 * Technicians, ...), each its own ir.actions.client record carrying a
 * different context, so this one component opens pinned to that role and
 * creates staff with it already set - the same arrangement the four invoice
 * menus use. "All Staff" is the same board across every role.
 *
 * The role is what grants the matching access group, so this screen is also
 * where you see who can reach what: the tab bar is the roles, each with its
 * headcount, and a row shows whether the person has a user account at all
 * (a role without one grants nothing). Assigning roles is manager-only and
 * enforced by the model, so the board shows the role and sends edits to the
 * employee form rather than writing it inline.
 */

import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { storeViewMode, storedViewMode } from "../../js/board_kanban";

// Roles in the order the hospital reads them, not alphabetically.
const ROLES = ["doctor", "nurse", "receptionist", "lab_technician", "pharmacist", "billing", "manager"];
const ROLE_LABEL = {
    doctor: _t("Doctors"),
    nurse: _t("Nurses"),
    receptionist: _t("Reception"),
    lab_technician: _t("Lab"),
    pharmacist: _t("Pharmacy"),
    billing: _t("Billing"),
    manager: _t("Managers"),
};
// Singular, for a row's own badge.
const ROLE_BADGE_LABEL = {
    doctor: _t("Doctor"),
    nurse: _t("Nurse"),
    receptionist: _t("Receptionist"),
    lab_technician: _t("Lab Technician"),
    pharmacist: _t("Pharmacist"),
    billing: _t("Billing Officer"),
    manager: _t("Hospital Manager"),
};
const ROLE_BADGE = {
    doctor: "hms-badge-teal",
    nurse: "hms-badge-blue",
    receptionist: "hms-badge-violet",
    lab_technician: "hms-badge-amber",
    pharmacist: "hms-badge-green",
    billing: "hms-badge-blue",
    manager: "hms-badge-rose",
};

const LIST_FIELDS = [
    "name", "hospital_ref", "hospital_role", "job_title", "department_id",
    "work_phone", "mobile_phone", "work_email", "user_id", "active",
    "specialization_ids", "qualification", "license_number", "consultation_fee",
    "hospital_currency_id", "experience_years",
];

const STAFF_DOMAIN = [["hospital_role", "!=", false]];
const SEARCH_LIMIT = 200;
const VIEW_KEY = "medico_hospital_management.staff_board.view";

export class StaffBoard extends Component {
    static template = "medico_hospital_management.StaffBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        // Each role's menu entry pins the board to that role; "All Staff"
        // passes nothing. The tabs stay live, so the role can still be
        // widened or switched without going back to the menu.
        const defaultRole = (this.props.action && this.props.action.context
            && this.props.action.context.default_role) || "all";

        this.state = proxy({
            loading: true,
            searchQuery: "",
            roleFilter: defaultRole,
            showArchived: false,
            // "list" | "kanban" (the card grid), remembered per browser.
            viewMode: storedViewMode(VIEW_KEY),
            staff: [],
            roleCounts: {},
            truncated: false,
            selected: null,
            canWrite: false,
        });

        this.debouncedLoad = debounce(() => this.load(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.load()]);
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async loadAccess() {
        // Only hospital managers may assign roles (enforced in the model);
        // everyone else gets a read-only directory.
        this.state.canWrite = await user
            .hasGroup("medico_hospital_management.group_hospital_manager")
            .catch(() => false);
    }

    _baseDomain() {
        const domain = [...STAFF_DOMAIN];
        if (this.state.showArchived) {
            domain.push(["active", "=", false]);
        }
        const q = this.state.searchQuery.trim();
        if (q) {
            domain.push("|", "|", "|", "|",
                ["name", "ilike", q], ["hospital_ref", "ilike", q], ["job_title", "ilike", q],
                ["work_phone", "ilike", q], ["work_email", "ilike", q]);
        }
        return domain;
    }

    async load() {
        this.state.loading = true;
        try {
            const base = this._baseDomain();
            const domain = this.state.roleFilter === "all"
                ? base
                : [...base, ["hospital_role", "=", this.state.roleFilter]];
            const context = { active_test: !this.state.showArchived };
            const [rows, groups] = await Promise.all([
                this.orm.searchRead("hr.employee", domain, LIST_FIELDS, {
                    order: "name asc",
                    limit: SEARCH_LIMIT + 1,
                    context,
                }),
                // The tabs carry their headcount, so the counts follow the
                // search and the archived toggle but not the chosen role.
                this.orm.formattedReadGroup("hr.employee", base, ["hospital_role"], ["__count"], { context })
                    .catch(() => []),
            ]);
            this.state.truncated = rows.length > SEARCH_LIMIT;
            this.state.staff = rows.slice(0, SEARCH_LIMIT);
            this.state.roleCounts = Object.fromEntries(
                groups
                    .filter((g) => g.hospital_role)
                    .map((g) => [g.hospital_role, g["__count"] || 0])
            );
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load staff."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    // ── Labels ────────────────────────────────────────────────────────── //

    get roleOptions() {
        return [
            { value: "all", label: _t("All") },
            ...ROLES.map((value) => ({ value, label: ROLE_LABEL[value] })),
        ];
    }

    roleCount(value) {
        if (value === "all") {
            return ROLES.reduce((n, r) => n + (this.state.roleCounts[r] || 0), 0);
        }
        return this.state.roleCounts[value] || 0;
    }

    roleLabel(role) {
        return ROLE_BADGE_LABEL[role] || role || "—";
    }

    roleBadgeClass(role) {
        return ROLE_BADGE[role] || "hms-badge-secondary";
    }

    /** The card's title follows the chosen role: "Nurses", or "Staff" when
     *  every role is shown. */
    get boardTitle() {
        return this.state.roleFilter === "all" ? _t("Staff") : ROLE_LABEL[this.state.roleFilter];
    }

    /** "New Nurse" on a role's own menu entry, "New Staff Member" on All
     *  Staff - the button says what it will actually create. */
    get newButtonLabel() {
        return this.state.roleFilter === "all"
            ? _t("New Staff Member")
            : _t("New %s", ROLE_BADGE_LABEL[this.state.roleFilter]);
    }

    get countLabel() {
        const n = this.state.staff.length;
        return n === 1 ? _t("1 staff member") : _t("%s staff members", n);
    }

    avatarUrl(id) {
        return `/web/image/hr.employee/${id}/image_1920`;
    }

    /** A role only grants access once the person has a user account. */
    hasAccess(rec) {
        return !!rec.user_id;
    }

    isDoctor(rec) {
        return rec.hospital_role === "doctor";
    }

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    setViewMode(mode) {
        if (this.state.viewMode === mode) return;
        this.state.viewMode = mode;
        storeViewMode(VIEW_KEY, mode);
    }

    // ── Handlers ──────────────────────────────────────────────────────── //

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    setRoleFilter(value) {
        this.state.roleFilter = value;
        this.load();
    }

    toggleArchived() {
        this.state.showArchived = !this.state.showArchived;
        this.load();
    }

    select(member) {
        this.state.selected = member;
    }

    closeDrawer() {
        this.state.selected = null;
    }

    // ── Navigation ────────────────────────────────────────────────────── //

    openNewForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.employee",
            views: [[false, "form"]],
            target: "current",
            context: this.state.roleFilter === "all" ? {} : { default_hospital_role: this.state.roleFilter },
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.employee",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedList() {
        if (this.state.roleFilter === "all") {
            this.action.doAction("medico_hospital_management.action_hospital_staff");
            return;
        }
        // Pinned to a role: the standard view shows the same people, and
        // creating from it keeps the role.
        this.action.doAction({
            type: "ir.actions.act_window",
            name: ROLE_LABEL[this.state.roleFilter],
            res_model: "hr.employee",
            views: [[false, "list"], [false, "kanban"], [false, "form"]],
            domain: [["hospital_role", "=", this.state.roleFilter]],
            context: { default_hospital_role: this.state.roleFilter },
            target: "current",
        });
    }

    /** A doctor's clinical screen is the Doctors board. */
    openDoctorBoard() {
        this.action.doAction("medico_hospital_management.caction_hospital_doctor_board");
    }

    viewAppointments() {
        const member = this.state.selected;
        if (!member || !this.isDoctor(member)) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Appointments · %s", member.name),
            res_model: "hospital.appointment",
            views: [[false, "list"], [false, "form"], [false, "calendar"]],
            domain: [["doctor_id", "=", member.id]],
            context: { default_doctor_id: member.id },
        });
    }
}

registry.category("actions").add("medico_hospital_management.StaffBoard", StaffBoard);
