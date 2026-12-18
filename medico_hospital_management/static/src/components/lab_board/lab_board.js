/** @odoo-module **/

/**
 * Friendly lab request board. Test Types (the reference catalog: name,
 * category, price, normal range) stays a native list - it's small,
 * manager/lab-tech config data, not an operational workflow screen.
 * Entering individual result values still requires the native form (an
 * editable one2many of hospital.lab.result) - out of scope here, same as
 * every other board's "browse + transition custom, detailed edit native"
 * boundary.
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

const STATE_LABEL = {
    draft: _t("Draft"),
    requested: _t("Requested"),
    sample_collected: _t("Sample Collected"),
    in_progress: _t("Processing"),
    done: _t("Results Ready"),
    cancelled: _t("Cancelled"),
};
const STATE_BADGE = {
    draft: "hms-badge-secondary",
    requested: "hms-badge-blue",
    sample_collected: "hms-badge-violet",
    in_progress: "hms-badge-amber",
    done: "hms-badge-green",
    cancelled: "hms-badge-rose",
};
const NEXT_ACTION = {
    draft: { method: "action_request", label: _t("Submit Request") },
    requested: { method: "action_collect_sample", label: _t("Collect Sample") },
    sample_collected: { method: "action_start_processing", label: _t("Start Processing") },
    in_progress: { method: "action_done", label: _t("Mark Done") },
};
const RESULT_STATUS_LABEL = { normal: _t("Normal"), low: _t("Below Normal"), high: _t("Above Normal"), critical: _t("Critical") };
const RESULT_STATUS_BADGE = {
    normal: "hms-badge-green",
    low: "hms-badge-blue",
    high: "hms-badge-amber",
    critical: "hms-badge-rose",
};

const DETAIL_FIELDS = [
    "name", "patient_id", "doctor_id", "date", "state", "priority",
    "test_type_ids", "test_ids", "notes", "invoice_count",
];

export class LabBoard extends Component {
    static template = "medico_hospital_management.LabBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    get requestCountLabel() {
        const n = this.state.requests.length;
        return n === 1 ? _t("1 request") : _t("%s requests", n);
    }

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            // Invoices are accounting documents: clinical staff see how many
            // there are (invoice_count) but cannot open them.
            canViewInvoices: false,
            canProcessLab: false,
            canCreate: false,
            isDoctor: false,
            doctorEmployeeId: false,
            searchQuery: "",
            statusFilter: "all",
            requests: [],
            selected: null,
            selectedLoading: false,
        });

        this.debouncedLoad = debounce(() => this.loadRequests(), 300);

        onWillStart(async () => {
            const [isBilling, canReadMove, canProcessLab, canCreate, isDoctor, doctorEmployees] = await Promise.all([
                user.hasGroup("medico_hospital_management.group_hospital_billing")
                    .then(async (isB) => isB || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
                    .catch(() => false),
                user.checkAccessRight("account.move", "read").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_lab_technician")
                    .then(async (isTech) => isTech || await user.hasGroup("medico_hospital_management.group_hospital_manager"))
                    .catch(() => false),
                user.checkAccessRight("hospital.lab.request", "create").catch(() => false),
                user.hasGroup("medico_hospital_management.group_hospital_doctor").catch(() => false),
                this.orm.searchRead(
                    "hr.employee",
                    [["user_id", "=", user.userId], ["hospital_role", "=", "doctor"]],
                    ["id"],
                    { limit: 1 }
                ).catch(() => []),
                this.loadRequests(),
            ]);
            this.state.canViewInvoices = isBilling && canReadMove;
            this.state.canProcessLab = canProcessLab;
            this.state.canCreate = canCreate;
            this.state.isDoctor = isDoctor;
            this.state.doctorEmployeeId = doctorEmployees.length ? doctorEmployees[0].id : false;
        });
    }

    get statusOptions() {
        return [
            { value: "all", label: _t("All") },
            { value: "draft", label: _t("Draft") },
            { value: "requested", label: _t("Requested") },
            { value: "sample_collected", label: _t("Sample Collected") },
            { value: "in_progress", label: _t("Processing") },
            { value: "done", label: _t("Results Ready") },
            { value: "cancelled", label: _t("Cancelled") },
        ];
    }

    stateLabel(s) {
        return STATE_LABEL[s] || s;
    }

    stateBadgeClass(s) {
        return STATE_BADGE[s] || "hms-badge-secondary";
    }

    nextAction(s) {
        if (s === "draft") {
            return NEXT_ACTION.draft;
        }
        if (this.state.canProcessLab) {
            return NEXT_ACTION[s] || null;
        }
        return null;
    }

    canCancel(r) {
        if (!r || r.state === "done" || r.state === "cancelled") {
            return false;
        }
        if (this.state.canProcessLab) {
            return true;
        }
        if (this.state.isDoctor && r.doctor_id && r.doctor_id[0] === this.state.doctorEmployeeId) {
            return true;
        }
        return false;
    }

    isUrgent(p) {
        return p === "1" || p === "2";
    }

    resultStatusLabel(s) {
        return RESULT_STATUS_LABEL[s] || s;
    }

    resultStatusBadge(s) {
        return RESULT_STATUS_BADGE[s] || "hms-badge-secondary";
    }

    async loadRequests() {
        this.state.loading = true;
        try {
            const domain = [];
            if (this.state.statusFilter !== "all") {
                domain.push(["state", "=", this.state.statusFilter]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                domain.push("|", ["patient_id", "ilike", q], ["doctor_id", "ilike", q]);
            }
            const rows = await this.orm.searchRead(
                "hospital.lab.request",
                domain,
                ["name", "patient_id", "doctor_id", "date", "state", "priority"],
                { order: "date desc, name desc", limit: 80 }
            );
            this.state.requests = rows;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load lab requests."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    setStatusFilter(value) {
        this.state.statusFilter = value;
        this.loadRequests();
    }

    async runTransition(id, method, ev) {
        if (ev) ev.stopPropagation();
        try {
            await this.orm.call("hospital.lab.request", method, [id]);
            await this.loadRequests();
            if (this.state.selected && this.state.selected.id === id) {
                await this.selectRequest(id);
            }
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    async selectRequest(id) {
        this.state.selected = { id };
        this.state.selectedLoading = true;
        try {
            const [rec] = await this.orm.read("hospital.lab.request", [id], DETAIL_FIELDS);
            rec.testTypeNames = rec.test_type_ids.length
                ? (await this.orm.read("hospital.lab.test.type", rec.test_type_ids, ["name"])).map((t) => t.name)
                : [];
            rec.results = rec.test_ids.length
                ? await this.orm.read("hospital.lab.result", rec.test_ids, ["test_type_id", "result_value", "result_status"])
                : [];
            this.state.selected = rec;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load lab request."), { type: "danger" });
            this.state.selected = null;
        } finally {
            this.state.selectedLoading = false;
        }
    }

    closeDrawer() {
        this.state.selected = null;
    }

    openNewForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.lab.request",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openFullRecord() {
        if (!this.state.selected) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.lab.request",
            res_id: this.state.selected.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedView() {
        this.action.doAction("medico_hospital_management.action_hospital_lab_request");
    }

    async viewLinked(actionMethod) {
        if (!this.state.selected) return;
        if (actionMethod === "action_view_invoices" && !this.state.canViewInvoices) {
            return;
        }
        try {
            const result = await this.orm.call("hospital.lab.request", actionMethod, [this.state.selected.id]);
            this.action.doAction(result);
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }
}

registry.category("actions").add("medico_hospital_management.LabBoard", LabBoard);
