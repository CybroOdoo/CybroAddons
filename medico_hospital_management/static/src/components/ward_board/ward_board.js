/** @odoo-module **/

/**
 * Wards & Beds: the shared list page shell (DESIGN.md "List pages",
 * scss/list_board.scss) - toolbar, then one card whose header carries the
 * occupancy and the actions - with two views of the same beds:
 *
 *   Map  - a card per ward with an occupancy bar and a grid of bed chips.
 *          This is the screen's reason to exist ("which wards have open beds
 *          right now"), so it stays the default and takes the card's body
 *          where other boards put their kanban.
 *   List - one row per bed (ward, type, status, patient, admission), which
 *          is what the old "Beds" menu item showed.
 *
 * Wires up bed transitions exposed by the model (action_set_reserved /
 * action_set_maintenance / action_set_available) while "occupied" only clears
 * via an IPD discharge or cancellation.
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
import { browser } from "@web/core/browser/browser";

const WARD_TYPE_LABEL = {
    general: _t("General"),
    icu: _t("ICU"),
    emergency: _t("Emergency"),
    maternity: _t("Maternity"),
    pediatric: _t("Pediatric"),
    surgical: _t("Surgical"),
    psychiatric: _t("Psychiatric"),
    oncology: _t("Oncology"),
};

const BED_TYPE_LABEL = { standard: _t("Standard"), deluxe: _t("Deluxe"), icu: _t("ICU"), isolation: _t("Isolation") };

const BED_STATE_LABEL = {
    available: _t("Available"),
    occupied: _t("Occupied"),
    maintenance: _t("Maintenance"),
    reserved: _t("Reserved"),
};
const BED_STATE_BADGE = {
    available: "hms-badge-green",
    occupied: "hms-badge-rose",
    maintenance: "hms-badge-amber",
    reserved: "hms-badge-blue",
};

const WARD_FIELDS = ["name", "code", "ward_type", "floor", "capacity",
                     "total_beds", "available_beds", "occupied_beds", "occupancy_rate"];
const BED_FIELDS = ["name", "ward_id", "bed_type", "state", "patient_id", "ipd_id"];

// This board's two views are the map and the bed list, not list/kanban,
// and the map is the default - so it remembers the choice itself rather
// than through js/board_kanban's helpers, which only round-trip
// "list"/"kanban" and fall back to the list.
const VIEW_KEY = "medico_hospital_management.ward_board.view";

function storedWardView() {
    try {
        return browser.localStorage.getItem(VIEW_KEY) === "list" ? "list" : "map";
    } catch {
        // Storage can be unavailable (private window, blocked site data).
        return "map";
    }
}

function storeWardView(mode) {
    try {
        browser.localStorage.setItem(VIEW_KEY, mode);
    } catch {
        // Not remembered - the board still works.
    }
}

export class WardBoard extends Component {
    static template = "medico_hospital_management.WardBoard";
    props = useProps(standardActionServiceProps);
    static components = { ControlPanel };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        this.state = proxy({
            loading: true,
            searchQuery: "",
            wardTypeFilter: "all",
            bedStateFilter: "all",
            viewMode: storedWardView(), // "map" | "list"
            wards: [],
            bedsByWard: {},
            beds: [],
            selectedBed: null,
            canCreate: false,
        });

        this.debouncedLoad = debounce(() => this.loadWards(), 300);

        onWillStart(async () => {
            await Promise.all([this.loadAccess(), this.loadWards()]);
        });
    }

    async loadAccess() {
        this.state.canCreate = await user.checkAccessRight("hospital.ward", "create").catch(() => false);
    }

    // ── Filters and labels ────────────────────────────────────────────── //

    get wardTypeOptions() {
        return Object.entries(WARD_TYPE_LABEL).map(([value, label]) => ({ value, label }));
    }

    get bedStateOptions() {
        return [
            { value: "all", label: _t("All beds") },
            ...Object.entries(BED_STATE_LABEL).map(([value, label]) => ({ value, label })),
        ];
    }

    get occupancyLabel() {
        return _t("%(occupied)s of %(total)s beds occupied", {
            occupied: this.totalOccupied, total: this.totalBeds,
        });
    }

    get bedCountLabel() {
        const n = this.state.beds.length;
        return n === 1 ? _t("1 bed") : _t("%s beds", n);
    }

    get totalBeds() {
        return this.state.wards.reduce((sum, w) => sum + w.total_beds, 0);
    }

    get totalOccupied() {
        return this.state.wards.reduce((sum, w) => sum + w.occupied_beds, 0);
    }

    get isMap() {
        return this.state.viewMode === "map";
    }

    setViewMode(mode) {
        const viewMode = mode === "list" ? "list" : "map";
        if (this.state.viewMode === viewMode) return;
        this.state.viewMode = viewMode;
        storeWardView(viewMode);
    }

    wardTypeLabel(t) {
        return WARD_TYPE_LABEL[t] || t || "—";
    }

    bedTypeLabel(t) {
        return BED_TYPE_LABEL[t] || t || "—";
    }

    bedStateLabel(s) {
        return BED_STATE_LABEL[s] || s;
    }

    bedStateBadge(s) {
        return BED_STATE_BADGE[s] || "hms-badge-secondary";
    }

    bedsFor(wardId) {
        return this.state.bedsByWard[wardId] || [];
    }

    /** A ward's own occupancy, as "3 / 8". */
    wardOccupancy(ward) {
        return `${ward.occupied_beds} / ${ward.total_beds}`;
    }

    // ── Loading ───────────────────────────────────────────────────────── //

    async loadWards() {
        this.state.loading = true;
        try {
            const wardDomain = [];
            if (this.state.wardTypeFilter !== "all") {
                wardDomain.push(["ward_type", "=", this.state.wardTypeFilter]);
            }
            const q = this.state.searchQuery.trim();
            if (q) {
                wardDomain.push("|", "|", ["name", "ilike", q], ["code", "ilike", q], ["bed_ids", "ilike", q]);
            }
            const wards = await this.orm.searchRead("hospital.ward", wardDomain, WARD_FIELDS, { order: "name asc" });
            this.state.wards = wards;

            const wardIds = wards.map((w) => w.id);
            const bedDomain = [["ward_id", "in", wardIds]];
            if (this.state.bedStateFilter !== "all") {
                bedDomain.push(["state", "=", this.state.bedStateFilter]);
            }
            const beds = wardIds.length
                ? await this.orm.searchRead("hospital.bed", bedDomain, BED_FIELDS, { order: "ward_id, name asc" })
                : [];

            const bedsByWard = {};
            for (const bed of beds) {
                (bedsByWard[bed.ward_id[0]] ||= []).push(bed);
            }
            this.state.beds = beds;
            this.state.bedsByWard = bedsByWard;
        } catch (err) {
            this.notification.add(err.message || _t("Failed to load wards."), { type: "danger" });
        } finally {
            this.state.loading = false;
        }
    }

    onSearchInput(ev) {
        this.state.searchQuery = ev.target.value;
        this.debouncedLoad();
    }

    onWardTypeChange(ev) {
        this.state.wardTypeFilter = ev.target.value;
        this.loadWards();
    }

    setBedStateFilter(value) {
        this.state.bedStateFilter = value;
        this.loadWards();
    }

    // ── Drawer ────────────────────────────────────────────────────────── //

    selectBed(bed) {
        this.state.selectedBed = bed;
    }

    closeDrawer() {
        this.state.selectedBed = null;
    }

    async runBedAction(method, bed) {
        const target = bed || this.state.selectedBed;
        if (!target) return;
        try {
            await this.orm.call("hospital.bed", method, [target.id]);
            await this.loadWards();
            if (this.state.selectedBed && this.state.selectedBed.id === target.id) {
                const refreshed = this.state.beds.find((b) => b.id === target.id);
                this.state.selectedBed = refreshed || null;
            }
        } catch (err) {
            this.notification.add(err.message || _t("Action failed."), { type: "danger" });
        }
    }

    openPatientRecord() {
        const patientId = this.state.selectedBed && this.state.selectedBed.patient_id && this.state.selectedBed.patient_id[0];
        if (!patientId) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.patient",
            res_id: patientId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openIpdRecord() {
        const ipdId = this.state.selectedBed && this.state.selectedBed.ipd_id && this.state.selectedBed.ipd_id[0];
        if (!ipdId) return;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.ipd",
            res_id: ipdId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openNewWardForm() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hospital.ward",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAdvancedWards() {
        this.action.doAction("medico_hospital_management.action_hospital_ward");
    }

    openAdvancedBeds() {
        this.action.doAction("medico_hospital_management.action_hospital_bed");
    }
}

registry.category("actions").add("medico_hospital_management.WardBoard", WardBoard);
