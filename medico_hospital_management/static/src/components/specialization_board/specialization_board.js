/** @odoo-module **/

/**
 * Specializations board - a tiny configuration model (name + code), so
 * this screen does more than browse: managers get an inline quick-add
 * row, and each card shows which doctors currently hold the
 * specialization (counted client-side from the Doctor-role employees,
 * which are a short list). Editing beyond name/code still goes to the native form.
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
import { DOCTOR_DOMAIN } from "../hospital_dashboard/dashboard_common";
import { storeViewMode, storedViewMode } from "../../js/board_kanban";

const VIEW_KEY = "medico_hospital_management.specialization_board.view";

const PREVIEW_DOCTORS = 3;

export class SpecializationBoard extends Component {
    static template = "medico_hospital_management.SpecializationBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            searchQuery: "",
            showArchived: false,
            // "list" | "kanban" (the card grid), remembered per browser.
            viewMode: storedViewMode(VIEW_KEY),
            specializations: [],
            doctorsBySpec: {},
            selected: null,
            canCreate: false,
            canWrite: false,
            newName: "",
            newCode: "",
            saving: false,
        });

        this.debouncedLoad = debounce(() => this.load(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.load()]);
        });
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async loadAccess() {
        const [canCreate, canWrite] = await Promise.all([
            user.checkAccessRight("hospital.specialization", "create").catch(() => false),
            user.checkAccessRight("hospital.specialization", "write").catch(() => false),
        ]);
        this.state.canCreate = canCreate;
        this.state.canWrite = canWrite;
    }

    async load() {
        this.state.loading = true;
        try {
            const domain = [];
            if (this.state.showArchived) {
                domain.push(["active", "=", false]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                domain.push("|", ["name", "ilike", q], ["code", "ilike", q]);
            }
            const [specs, doctors] = await Promise.all([
                this.orm.searchRead("hospital.specialization", domain, ["name", "code", "active"], {
                    order: "name asc",
                    context: { active_test: !this.state.showArchived },
                }),
                // Read access on doctors is broader than write on this model,
                // but a role without it just sees no doctor counts.
                this.orm.searchRead("hr.employee", [...DOCTOR_DOMAIN, ["specialization_ids", "!=", false]],
                    ["name", "specialization_ids"], { order: "name asc" }).catch(() => []),
            ]);
            const bySpec = {};
            for (const doc of doctors) {
                for (const sid of doc.specialization_ids) {
                    (bySpec[sid] ||= []).push({ id: doc.id, name: doc.name });
                }
            }
            this.state.specializations = specs;
            this.state.doctorsBySpec = bySpec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load specializations."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    // ── Derived ───────────────────────────────────────────────────────── //

    doctorsFor(specId) {
        return this.state.doctorsBySpec[specId] || [];
    }

    previewDoctors(specId) {
        return this.doctorsFor(specId).slice(0, PREVIEW_DOCTORS);
    }

    get isKanban() {
        return this.state.viewMode === "kanban";
    }

    setViewMode(mode) {
        if (this.state.viewMode === mode) return;
        this.state.viewMode = mode;
        storeViewMode(VIEW_KEY, mode);
    }

    countLabel(n) {
        return n === 1 ? _t("1 specialization") : _t("%s specializations", n);
    }

    get subtitle() {
        const specs = this.countLabel(this.state.specializations.length);
        const doctors = this.totalDoctorsCovered;
        return doctors
            ? _t("%(specs)s · %(doctors)s doctors covered", { specs, doctors })
            : specs;
    }

    extraDoctorCount(specId) {
        return Math.max(0, this.doctorsFor(specId).length - PREVIEW_DOCTORS);
    }

    get totalDoctorsCovered() {
        const ids = new Set();
        for (const s of this.state.specializations) {
            for (const d of this.doctorsFor(s.id)) {
                ids.add(d.id);
            }
        }
        return ids.size;
    }

    initials(name) {
        return (name || "")
            .split(/\s+/)
            .filter(Boolean)
            .slice(0, 2)
            .map((w) => w[0].toUpperCase())
            .join("");
    }

    // ── Handlers ──────────────────────────────────────────────────────── //

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    toggleArchived() {
        this.state.showArchived = !this.state.showArchived;
        this.load();
    }

    onNewNameInput(ev) {
        this.state.newName = ev.target.value;
    }

    onNewCodeInput(ev) {
        this.state.newCode = ev.target.value;
    }

    onQuickAddKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.quickAdd();
        }
    }

    async quickAdd() {
        const name = this.state.newName.trim();
        if (!name || this.state.saving) {
            return;
        }
        const existingName = this.state.specializations.find(
            (s) => s.name && s.name.trim().toLowerCase() === name.toLowerCase()
        );
        if (existingName) {
            this.notification.add(_t('A specialization with the name "%s" already exists.', name), { type: "danger" });
            return;
        }
        const code = this.state.newCode.trim();
        if (code) {
            const existingCode = this.state.specializations.find(
                (s) => s.code && s.code.trim().toLowerCase() === code.toLowerCase()
            );
            if (existingCode) {
                this.notification.add(_t('A specialization with the code "%s" already exists.', code), { type: "danger" });
                return;
            }
        }
        this.state.saving = true;
        try {
            const vals = { name };
            if (code) {
                vals.code = code;
            }
            await this.orm.create("hospital.specialization", [vals]);
            this.notification.add(_t('"%s" added.', name), { type: "success" });
            this.state.newName = "";
            this.state.newCode = "";
            await this.load();
        } catch (err) {
            this.notification.add(err.message || _t("Could not create specialization."), { type: "danger" });
        } finally {
            this.state.saving = false;
        }
    }

    select(spec) {
        this.state.selected = spec;
    }

    closeDrawer() {
        this.state.selected = null;
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.specialization",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openNewForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.specialization",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedList() {
        this.action.doAction("medico_hospital_management.action_hospital_specialization");
    }

    openDoctor(doc) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.employee",
            res_id: doc.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    viewDoctors() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Doctors · %s", this.state.selected.name),
            res_model: "hr.employee",
            views: [[false, "list"], [false, "form"]],
            domain: [...DOCTOR_DOMAIN, ["specialization_ids", "in", [this.state.selected.id]]],
            target: "current",
        });
    }

    async toggleArchive() {
        const rec = this.state.selected;
        if (!rec) return;
        try {
            await this.orm.write("hospital.specialization", [rec.id], { active: !rec.active });
            this.notification.add(rec.active ? _t("Specialization archived.") : _t("Specialization restored."), { type: "success" });
            this.state.selected = null;
            await this.load();
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.SpecializationBoard", SpecializationBoard);
