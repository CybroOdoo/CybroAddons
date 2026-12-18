/** @odoo-module **/

/**
 * Friendly, search-first patient directory client action.
 *
 * Deliberately not a rebuild of CRUD: browsing (search, filter, a list or a
 * kanban card grid - js/board_kanban.js - and a readable detail drawer) is
 * fully custom, but creating/editing a
 * patient's full record still routes to the native form view (already has
 * proper validation, stat buttons, chatter) - see openNewPatientForm/
 * openFullRecord. "Advanced View" in the header is the escape hatch back
 * to the standard list/form action for anyone who wants it.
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

const GENDER_LABEL = { male: _t("Male"), female: _t("Female"), other: _t("Other") };
const MARITAL_LABEL = { single: _t("Single"), married: _t("Married"), divorced: _t("Divorced"), widowed: _t("Widowed") };
const SEARCH_LIMIT = 60;
const VIEW_KEY = "medico_hospital_management.patient_board.view";

export class PatientBoard extends Component {
    static template = "medico_hospital_management.PatientBoard";
    // Registered as an ir.actions.client tag below, so the action framework
    // always injects action/actionId/updateActionState/className.
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            searchQuery: "",
            genderFilter: "all",
            viewMode: storedViewMode(VIEW_KEY), // "list" | "kanban"
            patients: [],
            total: 0,
            truncated: false,
            selected: null,
            selectedLoading: false,
            canCreate: false,
        });

        this.debouncedLoad = debounce(() => this.loadPatients(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.loadPatients()]);
        });
    }

    async loadAccess() {
        this.state.canCreate = await user.checkAccessRight("hospital.patient", "create").catch(() => false);
    }

    get genderOptions() {
        return [
            { value: "all", label: _t("All") },
            { value: "male", label: _t("Male") },
            { value: "female", label: _t("Female") },
            { value: "other", label: _t("Other") },
        ];
    }

    genderLabel(g) {
        return GENDER_LABEL[g] || g || "—";
    }

    maritalLabel(m) {
        return MARITAL_LABEL[m] || m || "—";
    }

    /** "70 yrs · Female", matching the list's age column. */
    ageGenderLabel(rec) {
        const age = rec.age ? _t("%s yrs", rec.age) : "—";
        return `${age} · ${this.genderLabel(rec.gender)}`;
    }

    /** Small (64px) rendition of the patient photo; only used when one exists. */
    avatarUrl(id) {
        return `/web/image/hospital.patient/${id}/image_1920/64x64`;
    }

    /** Up to two initials, shown instead of an empty placeholder photo. */
    initials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] || "?").slice(0, 2);
        return letters.toUpperCase();
    }

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    /** Both views show the same loaded patients, so switching needs no reload. */
    setViewMode(mode) {
        this.state.viewMode = mode;
        storeViewMode(VIEW_KEY, mode);
    }

    get countLabel() {
        const n = this.state.total;
        return n === 1 ? _t("1 patient") : _t("%s patients", n);
    }

    formatAddress(rec) {
        const parts = [rec.street, rec.city, rec.state_id && rec.state_id[1], rec.country_id && rec.country_id[1]];
        const joined = parts.filter(Boolean).join(", ");
        return joined || "—";
    }

    async loadPatients() {
        this.state.loading = true;
        try {
            const domain = [];
            if (this.state.genderFilter !== "all") {
                domain.push(["gender", "=", this.state.genderFilter]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                domain.push("|", "|", ["name", "ilike", q], ["patient_ref", "ilike", q], ["phone", "ilike", q]);
            }
            // bin_size: image_1920 comes back as a size label (or false), which
            // says whether a photo exists without downloading it.
            const [rows, total] = await Promise.all([
                this.orm.searchRead(
                    "hospital.patient",
                    domain,
                    ["name", "patient_ref", "age", "gender", "blood_group", "phone", "mobile", "image_1920"],
                    { order: "name asc", limit: SEARCH_LIMIT + 1, context: { bin_size: true } }
                ),
                this.orm.searchCount("hospital.patient", domain),
            ]);
            this.state.total = total;
            this.state.truncated = rows.length > SEARCH_LIMIT;
            this.state.patients = rows.slice(0, SEARCH_LIMIT);
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load patients."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    setGenderFilter(value) {
        this.state.genderFilter = value;
        this.loadPatients();
    }

    async selectPatient(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("hospital.patient", [id], [
                "name", "patient_ref", "age", "gender", "blood_group", "marital_status",
                "phone", "mobile", "email", "street", "city", "state_id", "country_id",
                "allergies", "chronic_diseases", "emergency_contact", "emergency_phone",
                "appointment_count", "opd_count", "ipd_count", "image_1920",
            ], { context: { bin_size: true } });
            this.state.selected = rec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load patient."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    openNewPatientForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.patient",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.patient",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedList() {
        this.action.doAction("medico_hospital_management.action_hospital_patient");
    }

    bookAppointment() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.appointment",
            views: [[false, "form"]],
            target: "current",
            context: { default_patient_id: this.state.selected.id },
        });
    }

    async viewLinked(actionMethod) {
        if (!this.state.selected) return;
        try {
            const result = await this.orm.call("hospital.patient", actionMethod, [this.state.selected.id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.PatientBoard", PatientBoard);
