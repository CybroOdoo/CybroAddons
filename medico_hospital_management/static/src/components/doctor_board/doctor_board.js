/** @odoo-module **/

/**
 * Doctors: the shared list page (DESIGN.md "List pages",
 * scss/list_board.scss) over the employees holding the Doctor hospital role
 * - there is no separate doctor model, so this is hr.employee filtered by
 * DOCTOR_DOMAIN. Doctors have no workflow, so the switch offers the list
 * and a card grid (.hms-kb-grid) rather than status lanes.
 *
 * Browsing (search, the specialization dropdown, the archived toggle, the
 * drawer) is custom; creating or editing a doctor still routes to the
 * employee form, where the medical profile sits under Work Information.
 * "Advanced View" opens the Doctors list action.
 */

import { Component, onWillStart, proxy, usePlugin, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import { registry } from "@web/core/registry";
import { formatCurrency } from "@web/core/currency";
import { user } from "@web/core/user";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { DOCTOR_DOMAIN } from "../hospital_dashboard/dashboard_common";
import { storeViewMode, storedViewMode } from "../../js/board_kanban";

const VIEW_KEY = "medico_hospital_management.doctor_board.view";

const SEARCH_LIMIT = 60;

export class DoctorBoard extends Component {
    static template = "medico_hospital_management.DoctorBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            searchQuery: "",
            specializationFilter: "all",
            showArchived: false,
            // "list" | "kanban" (the card grid), remembered per browser.
            viewMode: storedViewMode(VIEW_KEY),
            specializations: [],
            doctors: [],
            truncated: false,
            selected: null,
            selectedLoading: false,
            canWrite: false,
            canCreate: false,
            canCreateAppointment: false,
        });

        this.debouncedLoad = debounce(() => this.loadDoctors(), 300);

        onWillStart(async () => {
            // Specializations feed both the chips and the tag labels on
            // cards (searchRead only returns m2m ids), so load them first.
            await Promise.all([this.loadSpecializations(), this.loadAccess()]);
            await this.loadDoctors();
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async loadAccess() {
        const [canWrite, canCreate, canCreateAppt] = await Promise.all([
            user.checkAccessRight("hr.employee", "write").catch(() => false),
            user.checkAccessRight("hr.employee", "create").catch(() => false),
            user.checkAccessRight("hospital.appointment", "create").catch(() => false),
        ]);
        this.state.canWrite = canWrite;
        this.state.canCreate = canCreate;
        this.state.canCreateAppointment = canCreateAppt;
    }

    async loadSpecializations() {
        try {
            this.state.specializations = await this.orm.searchRead(
                "hospital.specialization", [], ["name"], { order: "name asc" }
            );
        } catch {
            this.state.specializations = [];
        }
    }

    async loadDoctors() {
        this.state.loading = true;
        try {
            const domain = [...DOCTOR_DOMAIN];
            if (this.state.showArchived) {
                domain.push(["active", "=", false]);
            }
            if (this.state.specializationFilter !== "all") {
                domain.push(["specialization_ids", "in", [this.state.specializationFilter]]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                domain.push("|", "|", "|",
                    ["name", "ilike", q], ["hospital_ref", "ilike", q],
                    ["work_phone", "ilike", q], ["work_email", "ilike", q]);
            }
            const rows = await this.orm.searchRead(
                "hr.employee",
                domain,
                ["name", "hospital_ref", "specialization_ids", "qualification", "experience_years",
                 "consultation_fee", "hospital_currency_id", "work_phone", "mobile_phone", "work_email", "active"],
                {
                    order: "name asc",
                    limit: SEARCH_LIMIT + 1,
                    context: { active_test: !this.state.showArchived },
                }
            );
            this.state.truncated = rows.length > SEARCH_LIMIT;
            this.state.doctors = rows.slice(0, SEARCH_LIMIT);
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load doctors."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    // ── Derived / formatting ─────────────────────────────────────────── //

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    setViewMode(mode) {
        if (this.state.viewMode === mode) return;
        this.state.viewMode = mode;
        storeViewMode(VIEW_KEY, mode);
    }

    get countLabel() {
        const n = this.state.doctors.length;
        return n === 1 ? _t("1 doctor") : _t("%s doctors", n);
    }

    /** Up to two initials, for a doctor with no photo. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    get specById() {
        return Object.fromEntries(this.state.specializations.map((s) => [s.id, s.name]));
    }

    /** @returns {string[]} names for a record's specialization ids */
    specNames(rec) {
        const byId = this.specById;
        return (rec.specialization_ids || []).map((id) => byId[id]).filter(Boolean);
    }

    avatarUrl(id) {
        return `/web/image/hr.employee/${id}/image_1920`;
    }

    fee(rec) {
        if (!rec.consultation_fee) {
            return "—";
        }
        return formatCurrency(rec.consultation_fee, rec.hospital_currency_id && rec.hospital_currency_id[0]);
    }

    experience(rec) {
        const n = rec.experience_years;
        if (!n) {
            return "";
        }
        return n === 1 ? _t("%s yr experience", n) : _t("%s yrs experience", n);
    }

    // ── Handlers ──────────────────────────────────────────────────────── //

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    /** @param {Event} ev - the specialization <select>'s change event. */
    onSpecializationChange(ev) {
        const val = ev.target.value;
        this.setSpecializationFilter(val === "all" ? "all" : parseInt(val, 10));
    }

    setSpecializationFilter(value) {
        this.state.specializationFilter = value;
        this.loadDoctors();
    }

    toggleArchived() {
        this.state.showArchived = !this.state.showArchived;
        this.loadDoctors();
    }

    async selectDoctor(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("hr.employee", [id], [
                "name", "hospital_ref", "specialization_ids", "qualification", "experience_years",
                "license_number", "consultation_fee", "hospital_currency_id", "work_phone", "mobile_phone", "work_email",
                "user_id", "appointment_count", "hospital_note", "active",
            ], { context: { active_test: false } });
            this.state.selected = rec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load doctor."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    openNewDoctorForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.employee",
            views: [[false, "form"]],
            target: "current",
            // Created from the Doctors menu, so it is a doctor: the role is
            // what puts the employee on this board (and grants the group).
            context: { default_hospital_role: "doctor" },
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
        this.action.doAction("medico_hospital_management.action_hospital_doctor");
    }

    async viewAppointments() {
        if (!this.state.selected) return;
        try {
            const result = await this.orm.call("hr.employee", "action_view_appointments", [this.state.selected.id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    newAppointment() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.appointment",
            views: [[false, "form"]],
            target: "current",
            context: { default_doctor_id: this.state.selected.id },
        });
    }

    async toggleArchive() {
        const rec = this.state.selected;
        if (!rec) return;
        try {
            await this.orm.write("hr.employee", [rec.id], { active: !rec.active });
            this.notification.add(rec.active ? _t("Doctor archived.") : _t("Doctor restored."), { type: "success" });
            this.state.selected = null;
            await this.loadDoctors();
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.DoctorBoard", DoctorBoard);
