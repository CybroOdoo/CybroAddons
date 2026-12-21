import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { formatCurrency } from "@web/core/currency";
import { deserializeDateTime, formatDate, formatDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { PlaceInput } from "../places/place_input";
import { RouteMap } from "../places/route_map";
import { modeInfo } from "../modes/freight_modes";
import { FreightAlert, accessDeniedProps } from "./freight_alert";
import { FreightHtmlInput } from "./html_input";
import { PartnerPicker } from "./partner_picker";

// remembered per browser, like Odoo's own sidebar folds
const SIDEBAR_KEY = "freight_console.sidebar_collapsed";
// the shipment (and step) that is open, kept for this browser tab so a refresh comes back to it
const OPEN_KEY = "freight_console.open";

const { DateTime } = luxon;

// home: what can be created in one click
const PARTNER_KINDS = {
    customer: { name: _t("New customer"), context: { default_customer_rank: 1 } },
    carrier: { name: _t("New carrier"), context: { default_is_freight_carrier: true, default_supplier_rank: 1 } },
    broker: { name: _t("New customs broker"), context: { default_freight_is_broker: true, default_supplier_rank: 1 } },
};

const CREATE_TILES = [
    { key: "inquiry", label: _t("New inquiry"), desc: _t("Customer wants a price"), icon: "person_add" },
    { key: "shipment", label: _t("New shipment"), desc: _t("Book a load end to end"), icon: "add_box" },
    { key: "customer", label: _t("New customer"), desc: _t("Who you ship for"), icon: "business_center" },
    { key: "carrier", label: _t("New carrier"), desc: _t("Truck, sea or air partner"), icon: "local_shipping" },
    { key: "broker", label: _t("New customs broker"), desc: _t("CHA at port, airport or ICD"), icon: "verified_user" },
    { key: "reports", label: _t("Reports"), desc: _t("PDF and Excel"), icon: "print" },
    { key: "dashboard", label: _t("Dashboard"), desc: _t("Charts and trends"), icon: "monitoring" },
];

// position of the truck on a row's lane bar, by stage
const LANE_PROGRESS = {
    draft: 0, quoting: 0, booked: 12, confirmed: 22,
    picked_up: 40, in_transit: 62, out_for_delivery: 84, delivered: 100,
};

// home: work queues, in the order the work happens. `action` is the button on each row.
const QUEUES = [
    {
        key: "inquiries", label: _t("New inquiries"), icon: "contact_support", create: "inquiry",
        empty: _t("No inquiry waiting.")
    },
    {
        key: "prices", label: _t("Get carrier prices"), icon: "sell", step: "quotes",
        action: _t("Request quotes"), empty: _t("Every load has carrier prices.")
    },
    {
        key: "book", label: _t("Book a carrier"), icon: "handshake", step: "quotes",
        action: _t("Compare & book"), empty: _t("No priced load waiting to be booked.")
    },
    {
        key: "customer_quote", label: _t("Quote the customer"), icon: "contract", step: "quotes",
        action: _t("Create quotation"), empty: _t("Every booked load has a customer quotation.")
    },
    {
        key: "customer_ok", label: _t("Waiting for customer OK"), icon: "hourglass_top", step: "quotes",
        action: _t("Customer accepted"), method: "freight_console_confirm_order", empty: _t("No quotation waiting for an answer.")
    },
    {
        key: "pickup", label: _t("Pickups due"), icon: "local_shipping", step: "dispatch",
        action: _t("Dispatch"), empty: _t("No pickup due today.")
    },
    {
        key: "late", label: _t("Late loads"), icon: "warning", tone: "down", step: "details",
        action: _t("Update ETA"), empty: _t("Nothing is late.")
    },
    {
        key: "pod", label: _t("Awaiting proof of delivery"), icon: "description", step: "documents",
        action: _t("Upload POD"), empty: _t("Every delivered load has its POD.")
    },
    {
        key: "verify", label: _t("Documents to verify"), icon: "fact_check", step: "documents",
        action: _t("Verify"), empty: _t("No customer document is waiting for verification.")
    },
    {
        key: "partners", label: _t("Partners"), icon: "groups", partners: true,
        empty: _t("No partners yet.")
    },
    {
        key: "invoice", label: _t("Ready to invoice"), icon: "receipt_long", step: "billing",
        action: _t("Invoice"), empty: _t("Nothing to invoice right now.")
    },
    { key: "open", label: _t("All open loads"), icon: "list_alt", create: "shipment", empty: _t("No open loads.") },
];

// margin suggested on a new customer quotation (the user can change it)
const DEFAULT_MARGIN = 15;

export const STEPS = [
    { key: "details", label: _t("Route"), icon: "signpost" },
    { key: "cargo", label: _t("Cargo"), icon: "inventory_2" },
    { key: "quotes", label: _t("Pricing"), icon: "balance" },
    { key: "dispatch", label: _t("Dispatch"), icon: "local_shipping" },
    { key: "documents", label: _t("Documents"), icon: "description" },
    { key: "billing", label: _t("Billing"), icon: "receipt_long" },
];

// intermodal shipments plan their legs between the cargo and the pricing
const LEGS_STEP = { key: "legs", label: _t("Legs"), icon: "alt_route" };

const DISPATCH_FLOW = [
    { stage: "booked", label: _t("Booked"), short: _t("Booked"), hint: _t("Carrier booked, waiting for their confirmation") },
    { stage: "confirmed", label: _t("Carrier confirmed"), short: _t("Confirmed"), hint: _t("Truck, vessel or flight assigned") },
    { stage: "picked_up", label: _t("Picked up"), short: _t("Picked up"), hint: _t("Cargo collected and BOL signed") },
    { stage: "in_transit", label: _t("In transit"), short: _t("In transit"), hint: _t("On the way") },
    { stage: "out_for_delivery", label: _t("Out for delivery"), short: _t("Final mile"), hint: _t("On the last leg to the consignee") },
    { stage: "delivered", label: _t("Delivered"), short: _t("Delivered"), hint: _t("Consignee received the cargo") },
];

const MODE_ICONS = {
    ftl: "local_shipping",
    ltl: "local_shipping",
    last_mile: "local_shipping",
    intermodal: "swap_horiz",
    ocean: "directions_boat",
    air: "flight",
    rail: "train",
};


const LIST_FILTERS = [
    { key: "all", label: _t("All") },
    { key: "planning", label: _t("Planning") },
    { key: "booked", label: _t("Booked") },
    { key: "moving", label: _t("Moving") },
    { key: "late", label: _t("Late") },
    { key: "delivered", label: _t("Delivered") },
];

const DOCS = [
    { key: "bol", label: _t("Bill of lading"), icon: "description", hint: _t("Signed by the driver at pickup") },
    { key: "awb", label: _t("Air waybill"), icon: "flight", hint: _t("Issued by the airline at handover") },
    { key: "pod", label: _t("Proof of delivery"), icon: "verified", hint: _t("Signed by the consignee; needed to invoice") },
    { key: "customs", label: _t("Customs declaration"), icon: "public", hint: _t("For cross-border, ocean and air loads") },
    { key: "dgun", label: _t("UN packaging certificate"), icon: "inventory_2", hint: _t("UN-approved packaging, for hazardous cargo") },
    { key: "dgpack", label: _t("Container packing certificate"), icon: "package_2", hint: _t("Sea shipments of hazardous cargo") },
];
// The transport document is called after the mode, like on the shipment form: bill of lading (sea, road),
// air waybill, rail waybill, courier receipt. The file behind it is the same one.
const BOL_BY_MODE = {
    ftl: { label: _t("Lorry receipt"), hint: _t("Signed by the driver at pickup") },
    ltl: { label: _t("Lorry receipt"), hint: _t("Signed by the driver at pickup") },
    ocean: { label: _t("Bill of lading"), hint: _t("Issued by the shipping line") },
    rail: { label: _t("Rail waybill"), hint: _t("Issued by the railroad at loading") },
    last_mile: { label: _t("Courier receipt"), hint: _t("Signed by the courier at pickup") },
};
function emptyCargoLine() {
    return { id: false, product_id: "", description: "", qty: 1, package_type_id: "", weight: 0, volume: 0 };
}

export class FreightConsole extends Component {
    static template = "freight_management_system.Console";
    static components = { FreightHtmlInput, PartnerPicker, PlaceInput, RouteMap };
    props = useProps();

    setup() {
        const orm = useService("orm");
        this._rawOrm = orm;
        // a refused action opens a plain dialog saying what cannot be done and why, instead of the technical one
        this.orm = {
            silent: orm.silent,
            call: (...args) => orm.call(...args).catch((error) => {
                if (this.explainError(error)) {
                    return new Promise(() => {});
                }
                throw error;
            }),
        };
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.STEPS = STEPS;
        this.DISPATCH_FLOW = DISPATCH_FLOW;
        this.LIST_FILTERS = LIST_FILTERS;
        this.DOCS = DOCS;
        this.state = proxy({
            boot: null,
            tab: "shipments",
            filter: "all",
            search: "",
            shipments: [],
            counts: {},
            leads: [],
            partners: [],
            home: null,
            homeStatus: "loading", // loading | ready | error
            homeError: "",
            tile: "open",
            tileChosen: false,
            boardSearch: "",
            updatedAt: null,
            view: "empty",
            current: null,
            step: "details",
            busy: false,
            form: {},
            cargo: [],
            quoteForm: { carrier: false, amount: "", transit: "" },
            quoteLeg: false,
            picker: null,
            portPicker: { open: false, term: "", results: [], loading: false },
            legForm: {
                mode: "ftl", origin: false, originPlace: "", originData: false,
                dest: false, destPlace: "", destData: false, start: "", end: "",
            },
            legFormKey: 0,
            editQuote: null,
            priceInput: "",
            marginInput: "",
            chargeForm: { product_id: "", price: "", qty: 1 },
            billAmount: "",
            leadForm: {},
            inquiry: null,
            sidebarCollapsed: browser.localStorage.getItem(SIDEBAR_KEY) === "1",
            cargoGuide: false,
            createMenu: false,
            panel: null,
            dgForm: null,
            permitForm: { kind: "peso", number: "", expiry: "" },
            rejectingCustomerDoc: { kind: null, reason: "" },
        });
        this.debouncedInquiry = useDebounced(() => this.loadInquiryContext(), 400);
        this.debouncedSearch = useDebounced(() => this.reloadSidebar(), 250);
        this.debouncedLegPlace = useDebounced(() => this.flushLegPlace(), 900);
        this.searchPorts = useDebounced(() => this.fetchClearancePorts(), 250);
        onWillStart(async () => {
            this.state.boot = await this.orm.call("stock.picking", "freight_console_bootstrap", []);
            await this.reloadSidebar();
            const activeId = this.props.action?.context?.active_shipment_id;
            if (activeId) {
                await this.openShipment(activeId);
            } else {
                await this.restoreOpenShipment();
            }
        });
    }

    // ------------------------------------------------------------------
    // formatting helpers
    // ------------------------------------------------------------------
    money(value) {
        return formatCurrency(value || 0, this.state.boot?.currency_id);
    }

    moneyIn(value, currencyId) {
        return formatCurrency(value || 0, currencyId || this.state.boot?.currency_id);
    }

    num(value, digits = 2) {
        return (value || 0).toLocaleString(undefined, { maximumFractionDigits: digits });
    }

    dt(value) {
        return value ? formatDateTime(deserializeDateTime(value), { showSeconds: false }) : "";
    }

    /** "Tue 2 Dec, 09:00" — the way dispatchers read appointments. */
    dayTime(value) {
        return value ? deserializeDateTime(value).toFormat("ccc d LLL, HH:mm") : "";
    }

    shortDate(value) {
        return value ? deserializeDateTime(value).toFormat("d LLL") : "";
    }

    relative(value) {
        if (!value) {
            return "";
        }
        const date = deserializeDateTime(value);
        const minutes = Math.abs(date.diffNow("minutes").minutes);
        return minutes < 1 ? _t("just now") : date.toRelative({ style: "short" });
    }



    modeIcon(key) {
        return MODE_ICONS[key] || "local_shipping";
    }

    cityOf(partner) {
        return partner ? partner.city || partner.name : "";
    }

    /** Position (0-100) of a stage along the dispatch track. */
    lanePos(stage) {
        const index = DISPATCH_FLOW.findIndex((d) => d.stage === stage);
        return index < 0 ? 0 : (index / (DISPATCH_FLOW.length - 1)) * 100;
    }

    laneState(stage, late) {
        if (late) {
            return "late";
        }
        if (["draft", "quoting"].includes(stage)) {
            return "planning";
        }
        return stage === "delivered" ? "delivered" : "active";
    }

    date(value) {
        return value ? formatDate(deserializeDateTime(value)) : "";
    }

    toInput(value) {
        return value ? deserializeDateTime(value).toFormat("yyyy-MM-dd'T'HH:mm") : "";
    }

    toServer(value) {
        return value ? serializeDateTime(DateTime.fromISO(value)) : false;
    }

    sameId(a, b) {
        return parseInt(a) === b;
    }

    modeLabel(value) {
        return this.state.boot.modes.find((m) => m.value === value)?.label || "";
    }

    get current() {
        return this.state.current;
    }

    get isNew() {
        return this.state.view === "new";
    }

    /** The steps of the open shipment: intermodal ones have a Legs step before pricing. */
    get steps() {
        // billing is for those with accounting rights: the Stock Team and the sales roles do not see it
        const base = this.state.boot?.is_finance ? STEPS : STEPS.filter((s) => s.key !== "billing");
        if (this.current?.mode !== "intermodal") {
            return base;
        }
        const index = base.findIndex((s) => s.key === "quotes");
        return [...base.slice(0, index), LEGS_STEP, ...base.slice(index)];
    }

    get stepIndex() {
        return this.steps.findIndex((s) => s.key === this.state.step);
    }

    get hasLegs() {
        return !!this.current?.legs?.length;
    }

    /** Legs can be added until the cargo is on its way. */
    get legsEditable() {
        return ["draft", "quoting", "booked", "confirmed"].includes(this.current.stage) && this.current.state !== "cancel"
            && !this.routeLock.locked;
    }

    stepClass(step) {
        const current = this.current;
        return {
            o_active: this.state.step === step.key,
            o_done: Boolean(current?.steps_done?.[step.key]),
            o_locked: this.isNew && step.key !== "details",
        };
    }

    dispatchClass(item) {
        const current = this.current;
        const order = ["draft", "quoting", ...DISPATCH_FLOW.map((d) => d.stage)];
        const reached = order.indexOf(current.stage);
        const index = order.indexOf(item.stage);
        return {
            o_done: index < reached || (index === reached && item.stage === "delivered"),
            o_current: index === reached && item.stage !== "delivered",
            o_late: index === reached && current.late,
        };
    }

    stageTone(stage, late = false) {
        if (late) {
            return "late";
        }
        if (["draft", "quoting"].includes(stage)) {
            return "planning";
        }
        if (["booked", "confirmed"].includes(stage)) {
            return "booked";
        }
        return stage === "delivered" ? "delivered" : "moving";
    }

    docStatusLabel(status) {
        return { done: _t("Received"), pending: _t("Pending"), missing: _t("Missing"), na: _t("Not required") }[status];
    }

    moveStatus(move) {
        if (move.state === "draft") {
            return { label: _t("Draft"), tone: "muted" };
        }
        if (["paid", "in_payment"].includes(move.payment_state)) {
            return { label: _t("Paid"), tone: "success" };
        }
        if (move.payment_state === "partial") {
            return { label: _t("Partially paid"), tone: "warning" };
        }
        return { label: _t("Open"), tone: "info" };
    }

    // ------------------------------------------------------------------
    // RPC wrapper
    // ------------------------------------------------------------------
    async run(method, args, { success, reopen = true } = {}) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const result = await this._rawOrm.call("stock.picking", method, args);
            if (success) {
                this.notification.add(success, { type: "success" });
            }
            if (reopen && typeof result === "number") {
                await this.openShipment(result, { keepStep: true });
                await this.reloadSidebar();
            }
            return result;
        } catch (error) {
            if (!this.explainError(error)) {
                throw error;
            }
        } finally {
            this.state.busy = false;
        }
    }

    /**
     * Say in plain words why an action was refused: not allowed for this role, or not possible yet.
     * Returns false for any other error (a bug), which keeps the standard error dialog.
     */
    explainError(error) {
        const kind = error?.data?.name || "";
        const message = (error?.data?.message || "").trim();
        if (!message) {
            return false;
        }
        let title, body, tone = "warn", lines = [];
        if (kind.endsWith("AccessError")) {
            // Odoo's own access texts are technical; ours ("Only the Stock Team can ...") already read well
            const technical = /Uh-oh|not allowed to access|enough rights|top-secret|Blame the following/i.test(message);
            console.error("Access error (hidden from the user):", message, error);
            this.dialog.add(FreightAlert, accessDeniedProps(technical ? "" : message));
            return true;
        } else if (kind.endsWith("UserError") || kind.endsWith("ValidationError")) {
            title = _t("This cannot be done yet");
            body = message;
        } else {
            return false;
        }
        this.dialog.add(FreightAlert, { title, body, tone, lines });
        return true;
    }

    // ------------------------------------------------------------------
    // sidebar
    // ------------------------------------------------------------------
    async reloadSidebar() {
        this.state.homeStatus = "loading";
        let list, leads, home;
        try {
            [list, leads, home] = await Promise.all([
                this.orm.call("stock.picking", "freight_console_list", [this.state.search, this.state.filter]),
                this.orm.call("stock.picking", "freight_console_leads", [this.state.search]),
                this.orm.call("stock.picking", "freight_console_home", []),
            ]);
        } catch (error) {
            // never fall through to an "all done" empty state: the queues are unknown, not empty
            this.state.homeStatus = "error";
            this.state.homeError = error?.data?.message || error?.message || _t("The server could not be reached.");
            return;
        }
        this.state.homeStatus = "ready";
        this.state.homeError = "";
        this.state.shipments = list.shipments;
        this.state.counts = list.counts;
        this.state.leads = leads;
        this.state.home = home;
        if (this.state.tile === "partners") {
            await this.loadPartners();
        }
        this.pickDefaultQueue();
        this.state.updatedAt = DateTime.now().toFormat("HH:mm");
    }

    // ------------------------------------------------------------------
    // operations board
    // ------------------------------------------------------------------
    retryHome() {
        return this.reloadSidebar();
    }

    goHome() {
        this.state.view = "empty";
        this.state.current = null;
        this.rememberOpen();
        this.reloadSidebar();
    }

    toggleSidebar() {
        this.state.sidebarCollapsed = !this.state.sidebarCollapsed;
        browser.localStorage.setItem(SIDEBAR_KEY, this.state.sidebarCollapsed ? "1" : "0");
    }

    get isBoard() {
        return this.state.view === "empty";
    }

    /** Work queues with their counts (inquiries come from CRM, the rest from the loads). */
    get queues() {
        // the "to invoice" queue leads to billing, which only those with accounting rights see
        return QUEUES.filter((q) => (q.key !== "invoice" || this.state.boot?.is_finance)
                && (q.key !== "verify" || this.state.boot?.can_verify_docs)).map((q) => ({
            ...q,
            count: q.key === "inquiries" ? this.state.leads.length
                : (this.state.home?.counts?.[q.key] || 0),
        }));
    }

    get queue() {
        return this.queues.find((q) => q.key === this.state.tile) || this.queues.at(-1);
    }

    /** Things waiting for someone: every queue but "all open" and the partner directory (not work). */
    get todoCount() {
        return this.queues.filter((q) => q.key !== "open" && q.key !== "partners").reduce((n, q) => n + q.count, 0);
    }

    /** The few hard numbers beside the date on the home header. */
    get homeFacts() {
        const n = (key) => this.queues.find((q) => q.key === key)?.count || 0;
        return [
            { key: "todo", label: _t("to do"), n: this.todoCount, queue: "open", title: _t("Show all open loads") },
            { key: "late", label: _t("late"), n: n("late"), tone: n("late") ? "down" : "", queue: "late", title: _t("Show late loads") },
            { key: "pickup", label: _t("pickups due"), n: n("pickup"), queue: "pickup", title: _t("Show pickups due") },
            { key: "invoice", label: _t("to invoice"), n: n("invoice"), queue: "invoice", title: _t("Show loads ready to invoice") },
        ];
    }

    /** How far along its lane a load is, from booking to delivery (0-100). */
    laneProgress(row) {
        return LANE_PROGRESS[row.stage] ?? 0;
    }

    /** Creation boxes split in two strips: things you create, places you go. */
    get createGroups() {
        const go = ["reports", "dashboard"];
        return [
            { key: "new", label: _t("Create"), tiles: CREATE_TILES.filter((t) => !go.includes(t.key)) },
            { key: "go", label: _t("Go to"), tiles: CREATE_TILES.filter((t) => go.includes(t.key)) },
        ];
    }

    get todayLabel() {
        return DateTime.now().toFormat("cccc, d LLLL");
    }

    selectTile(key) {
        this.state.tile = key;
        this.state.tileChosen = true;
        this.state.boardSearch = "";
        if (key === "partners") {
            this.loadPartners();
        }
    }

    async loadPartners() {
        this.state.partners = await this.orm.call("stock.picking", "freight_console_partners", []);
    }

    /** Open the partner form (phone, mobile, e-mail, address, notes, its shipments); refresh the list when it closes. */
    openPartner(partner) {
        this.action.doAction(
            { type: "ir.actions.act_window", res_model: "res.partner", res_id: partner.id, views: [[false, "form"]] },
            { onClose: () => this.reloadSidebar() }
        );
    }

    /** The first queue with work in it: what the user sees on arrival. */
    pickDefaultQueue() {
        if (this.state.tileChosen) {
            return;
        }
        const first = this.queues.find((q) => q.key !== "open" && q.count);
        this.state.tile = first ? first.key : "open";
    }

    /** The button on a row: the queue's own action, or the load's flag in "All open loads". */
    rowAction(row) {
        const q = this.queue;
        if (q.action) {
            if (q.key === "prices" && row.flag?.key !== "quote") {
                return { label: _t("Enter prices"), step: "quotes" };
            }
            return { label: q.action, step: q.step, method: q.key === "prices" ? "freight_console_request_quotes" : q.method };
        }
        return row.flag?.action ? { label: row.flag.action, step: row.flag.step, method: row.flag.method } : null;
    }

    async runRowAction(row) {
        const act = this.rowAction(row);
        if (!act) {
            return this.openAt(row.id);
        }
        if (act.method) {
            await this.run(act.method, [row.id], { success: _t("%(action)s: %(load)s", { action: act.label, load: row.name }), reopen: false });
            await this.reloadSidebar();
            return;
        }
        await this.openAt(row.id, act.step);
    }

    async create(key) {
        if (key === "inquiry") {
            return this.newLead();
        }
        if (key === "shipment") {
            return this.newShipment();
        }
        if (PARTNER_KINDS[key]) {
            this.state.createMenu = false;
            this.state.panel = {
                type: "partner", kind: key, title: PARTNER_KINDS[key].name,
                form: {
                    name: "", email: "", phone: "", street: "", city: "", zip: "", country_id: "", currency_id: "", vat: "",
                    // carrier details: every mode is served until you untick it, like on the contact form
                    rating: "", preferred: false, mode_ids: this.state.boot.transport_modes.map((m) => m.id),
                    country_ids: [], dg_approved: false, dg_license_number: "", dg_license_expiry: "", dg_license_file: "", dg_license_filename: "",
                },
            };
            return;
        }
        if (key === "reports") {
            return this.action.doAction("freight_management_system.action_freight_report_wizard");
        }
        return this.action.doAction("freight_management_system.action_freight_dashboard");
    }

    get CONTACT_LISTS() {
        return [
            { action: "action_freight_customers", label: _t("Customers"), icon: "business_center" },
            { action: "action_freight_carriers", label: _t("Carriers"), icon: "local_shipping" },
            { action: "action_freight_brokers", label: _t("Customs brokers"), icon: "verified_user" },
        ];
    }

    /** Open the list of customers, carriers or customs brokers (the same lists as the Contacts menu). */
    openContacts(action) {
        return this.action.doAction(`freight_management_system.${action}`);
    }

    async sendOptions() {
        const action = await this.orm.call("stock.picking", "action_freight_send_options", [[this.current.id]]);
        await this.action.doAction(action);
    }

    async copyOptionsLink() {
        const link = await this.orm.call("stock.picking", "freight_console_options_link", [this.current.id]);
        try {
            await browser.navigator.clipboard.writeText(link);
            this.notification.add(_t("Options link copied. Paste it in a message to the customer."), { type: "success" });
        } catch {
            window.prompt(_t("Copy this link"), link);
        }
    }

    async replanDates() {
        const action = await this.orm.call("stock.picking", "action_freight_replan", [[this.current.id]]);
        await this.action.doAction(action, { onClose: () => this.openShipment(this.current.id, { keepStep: true }) });
    }

    async prepayOverride() {
        const action = await this.orm.call("stock.picking", "action_freight_prepay_override", [[this.current.id]]);
        await this.action.doAction(action, { onClose: () => this.openShipment(this.current.id, { keepStep: true }) });
    }

    async copyDocsLink() {
        const link = await this.orm.call("stock.picking", "freight_console_docs_link", [this.current.id]);
        try {
            await browser.navigator.clipboard.writeText(link);
            this.notification.add(_t("Upload link copied. Paste it in a message to the customer."), { type: "success" });
        } catch {
            window.prompt(_t("Copy this link"), link);
        }
    }

    async sendDocsRequest() {
        const action = await this.orm.call("stock.picking", "action_freight_send_docs_request", [[this.current.id]]);
        await this.action.doAction(action);
    }

    async printOptions() {
        const action = await this.orm.call("stock.picking", "action_freight_print_options", [[this.current.id]]);
        await this.action.doAction(action);
    }

    async printShipment() {
        const action = await this.orm.call("stock.picking", "action_freight_print_summary", [[this.current.id]]);
        await this.action.doAction(action);
    }

    get boardRows() {
        const term = this.state.boardSearch.trim().toLowerCase();
        const match = (...parts) => !term || parts.join(" ").toLowerCase().includes(term);
        if (this.state.tile === "partners") {
            return this.state.partners.filter((p) => match(p.name, p.phone, p.email));
        }
        if (this.state.tile === "inquiries") {
            return this.state.leads.filter((l) => match(l.customer, l.name, l.origin, l.destination, l.cargo));
        }
        return (this.state.home?.rows || []).filter(
            (r) => r.scopes.includes(this.state.tile) && match(r.name, r.origin, r.destination, r.customer, r.carrier)
        );
    }

    whenLabel(kind) {
        return { done: _t("Delivered"), eta: _t("ETA"), pickup: _t("Pickup") }[kind];
    }

    /** Next 7 days of pickups and deliveries, grouped by local day. */
    get upcomingDays() {
        const today = DateTime.now().startOf("day");
        const groups = [];
        for (const ev of this.state.home?.upcoming || []) {
            const when = deserializeDateTime(ev.when);
            const diff = Math.round(when.startOf("day").diff(today, "days").days);
            const label = diff === 0 ? _t("Today") : diff === 1 ? _t("Tomorrow") : when.toFormat("cccc d LLL");
            let group = groups.at(-1);
            if (!group || group.label !== label) {
                group = { label, events: [] };
                groups.push(group);
            }
            group.events.push({
                ...ev, time: when.toFormat("HH:mm"),
                kindLabel: ev.kind === "pickup" ? _t("Pickup") : _t("Delivery")
            });
        }
        return groups;
    }

    shortDay(value) {
        return value ? deserializeDateTime(value).toFormat("ccc d LLL") : "—";
    }

    /** 7 segments: planning, then the six dispatch milestones. */
    progress(row) {
        const order = ["quoting", "booked", "confirmed", "picked_up", "in_transit", "out_for_delivery", "delivered"];
        const reached = row.stage === "draft" ? 0 : order.indexOf(row.stage);
        return order.map((stage, i) => ({
            key: stage,
            cls: i < reached || (row.stage === "delivered") ? "o_done" : i === reached && row.stage !== "draft" ? "o_now" : "",
        }));
    }

    async openAt(id, step) {
        await this.openShipment(id);
        if (step) {
            this.state.step = step;
        }
    }


    async refreshBoard() {
        await this.reloadSidebar();
        this.notification.add(_t("Board updated"), { type: "info" });
    }


    setTab(tab) {
        this.state.tab = tab;
    }

    setFilter(key) {
        this.state.filter = key;
        this.reloadSidebar();
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        this.debouncedSearch();
    }

    // ------------------------------------------------------------------
    // open / new
    // ------------------------------------------------------------------
    async openShipment(id, { keepStep = false } = {}) {
        const data = await this.orm.call("stock.picking", "freight_console_read", [id]);
        const sameRecord = this.state.current?.id === data.id;
        this.state.current = data;
        this.state.view = "shipment";
        this.loadForms(data);
        if (!(keepStep && sameRecord)) {
            this.state.step = data.next_action?.step || "details";
            this.state.picker = null;
        }
        this.rememberOpen();
    }

    /** Keep the open shipment and its step for this tab: a refresh of the page comes back to them. */
    rememberOpen() {
        try {
            if (this.state.view === "shipment" && this.state.current?.id) {
                browser.sessionStorage.setItem(OPEN_KEY, JSON.stringify({ id: this.state.current.id, step: this.state.step }));
            } else {
                browser.sessionStorage.removeItem(OPEN_KEY);
            }
        } catch {
            // storage unavailable (private mode...): the refresh simply starts at the list
        }
    }

    async restoreOpenShipment() {
        let saved;
        try {
            saved = JSON.parse(browser.sessionStorage.getItem(OPEN_KEY) || "null");
        } catch {
            saved = null;
        }
        if (!saved?.id) {
            return;
        }
        try {
            await this.openShipment(saved.id);
            if (this.steps.some((step) => step.key === saved.step)) {
                this.state.step = saved.step;
                this.rememberOpen();
            }
        } catch {
            // the shipment is gone or no longer visible: start at the list
            this.state.view = "empty";
            this.state.current = null;
            this.rememberOpen();
        }
    }

    loadForms(data) {
        this.state.form = {
            customer: data.customer,
            pickup: data.pickup,
            delivery: data.delivery,
            mode: data.mode,
            pickup_mode: data.pickup_mode,
            delivery_mode: data.delivery_mode,
            pickup_addr: this.addressOf(data.pickup),
            delivery_addr: this.addressOf(data.delivery),
            direction: data.direction || "",
            pickup_contact: data.pickup_contact || "",
            pickup_phone: data.pickup_phone || "",
            delivery_contact: data.delivery_contact || "",
            delivery_phone: data.delivery_phone || "",
            customs_by: data.customs.by,
            broker_id: data.customs.broker_id || "",
            clearance_point: data.customs.point,
            clearance_port_id: data.customs.port_id || "",
            clearance_port: data.customs.port_id
                ? { id: data.customs.port_id, name: data.customs.port_name, port_type: data.customs.port_type }
                : null,
            legacy_clearance_name: data.customs.legacy_place || "",
            customs_fee: data.customs.fee || "",
            customs_fee_currency_id: data.customs.fee_currency_id || "",
            customs_cost: data.customs.cost || "",
            customs_cost_currency_id: data.customs.cost_currency_id || "",
            pickup_date: this.toInput(data.pickup_date),
            eta: this.toInput(data.eta),
            customer_budget: data.customer_budget || "",
            budget_currency_id: data.budget_currency_id,
            instructions: data.instructions,
        };
        this.state.cargo = data.cargo.map((line) => ({
            id: line.id,
            product_id: line.product_id,
            description: line.description,
            qty: line.qty,
            package_type_id: line.package_type_id || "",
            package_type_name: line.package_type || "",
            weight: line.weight,
            volume: line.volume,
            _manual: !!line.measured,
        }));
        if (!this.state.cargo.length) {
            this.state.cargo.push(emptyCargoLine());
        }
        // customer price: the quotation's line-haul price, else the booked cost plus the default margin
        if (data.billing.order) {
            this.setPrice(String(data.billing.order.lines[0]?.price ?? ""));
        } else {
            this.setMargin(String(DEFAULT_MARGIN));
        }
        this.state.quoteForm = { carrier: false, amount: "", transit: "" };
        this.state.quoteLeg = false;
        this.resetLegForm();
        this.state.editQuote = null;
        this.state.billAmount = data.billing.cost ? String(data.billing.cost) : "";
    }

    newShipment() {
        this.state.current = null;
        this.state.view = "new";
        this.rememberOpen();
        this.state.step = "details";
        this.state.form = {
            customer: false,
            pickup: false,
            delivery: false,
            mode: "ftl",
            pickup_mode: "collect",
            delivery_mode: "deliver",
            pickup_addr: this.addressOf(null),
            delivery_addr: this.addressOf(null),
            direction: "",
            pickup_contact: "",
            pickup_phone: "",
            delivery_contact: "",
            delivery_phone: "",
            customs_by: "own",
            broker_id: "",
            clearance_point: "",
            clearance_port_id: "",
            clearance_port: null,
            legacy_clearance_name: "",
            customs_fee: "",
            customs_fee_currency_id: this.state.boot?.currency_id || "",
            customs_cost: "",
            customs_cost_currency_id: "",
            pickup_date: DateTime.now().plus({ days: 1 }).set({ hour: 9, minute: 0 }).toFormat("yyyy-MM-dd'T'HH:mm"),
            eta: "",
            customer_budget: "",
            budget_currency_id: "",
            instructions: "",
        };
        this.state.cargo = [emptyCargoLine()];
    }

    newLead() {
        this.state.view = "lead";
        this.state.current = null;
        this.rememberOpen();
        this.state.leadForm = { partner: false, email: "", phone: "", origin: "", destination: "", origin_place: false, destination_place: false, mode: "ftl", direction: "", cargo: "" };
        this.state.inquiry = null;
    }

    async goStep(key) {
        if (this.isNew && key !== "details") {
            return;
        }
        if (this.state.step === "legs" && key !== "legs") {
            await this.commitLegs();
        }
        this.state.step = key;
        this.rememberOpen();
    }

    /** Where "Continue" leads from the cargo: the cargo is locked once the customer's order exists, so the work
     * moves on to dispatch; before that it is the next step (pricing). */
    get cargoContinueStep() {
        const dispatch = this.steps.find((step) => step.key === "dispatch");
        if (this.cargoLocked && this.cargoLock.hard_stop && dispatch) {
            return dispatch;
        }
        return this.steps[this.stepIndex + 1];
    }

    async continueFromCargo() {
        const target = this.cargoContinueStep;
        if (target) {
            await this.goStep(target.key);
        }
    }

    async nextStep() {
        const next = this.steps[this.stepIndex + 1];
        if (next) {
            await this.goStep(next.key);
        }
    }

    // ------------------------------------------------------------------
    // leads
    // ------------------------------------------------------------------
    setLeadPlace(side, text, place) {
        this.state.leadForm[side] = text;
        this.state.leadForm[`${side}_place`] = place || false;
        this.debouncedInquiry();
    }

    /** The inquiry contact: an existing (or new) res.partner; fills email and phone. */
    setLeadContact(partner) {
        const form = this.state.leadForm;
        form.partner = partner || false;
        form.email = partner?.email || "";
        form.phone = partner?.phone || "";
        this.debouncedInquiry();
    }

    setLeadMode(mode) {
        this.state.leadForm.mode = mode;
        this.debouncedInquiry();
    }

    /** Route and customer shown beside the inquiry form. */
    async loadInquiryContext() {
        if (this.state.view !== "lead") {
            return;
        }
        const form = this.state.leadForm;
        const context = await this.orm.silent.call("stock.picking", "freight_console_inquiry_context", [{
            partner_id: form.partner && form.partner.id,
            origin: form.origin,
            destination: form.destination,
            origin_place: form.origin_place,
            destination_place: form.destination_place,
            mode: form.mode,
        }]);
        if (this.state.view === "lead") {
            this.state.inquiry = context;
        }
    }

    mapPoint(side) {
        const form = this.state.leadForm;
        const place = form[`${side}_place`];
        return place && { lat: place.lat, lon: place.lon, label: place.city || place.name };
    }

    customerSub(cust) {
        return [cust.contact, [cust.city, cust.country].filter(Boolean).join(", ")].filter(Boolean).join(" · ");
    }

    kmText(km) {
        return km === null || km === undefined ? "—" : `${km.toLocaleString()} km`;
    }

    inquiryMoney(value) {
        return value === null || value === undefined ? "—" : formatCurrency(value, this.state.inquiry?.currency_id, { digits: [0, 0] });
    }

    async saveLead() {
        const { partner, ...form } = this.state.leadForm;
        const leadId = await this.run("freight_console_create_lead", [{ ...form, partner_id: partner && partner.id }], {
            success: _t("Lead created in CRM"),
            reopen: false,
        });
        if (leadId) {
            this.state.tab = "leads";
            this.state.view = "empty";
            this.rememberOpen();
            await this.reloadSidebar();
        }
    }

    async convertLead(lead) {
        await this.run("freight_console_convert_lead", [lead.id], {
            success: _t("Shipment created from %s", lead.name),
        });
        this.state.tab = "shipments";
        this.state.step = "details";
    }

    openLead(lead) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "crm.lead",
            res_id: lead.id,
            views: [[false, "form"]],
        });
    }

    // ------------------------------------------------------------------
    // details & cargo (stock.picking / stock.move)
    // ------------------------------------------------------------------
    setFormPartner(key, partner) {
        this.state.form[key] = partner;
        if (key === "pickup" || key === "delivery") {
            this.state.form[key + "_addr"] = this.addressOf(partner);
        }
    }

    /** The street / city / ZIP / country of a contact, as the editable address of the route step. */
    /** Customs only matter when the cargo crosses a border (pickup and delivery in different countries). */
    get customsNeeded() {
        const f = this.state.form;
        const country = (addr, partner) => String(addr?.country_id || partner?.country_id || "");
        const from = country(f.pickup_mode === "collect" ? f.pickup_addr : null, f.pickup);
        const to = country(f.delivery_mode === "deliver" ? f.delivery_addr : null, f.delivery);
        if (from && to) {
            return from !== to;
        }
        return f.mode === "ocean" || f.mode === "air" || f.mode === "intermodal";
    }

    addressOf(p) {
        return {
            street: p?.street || "",
            street2: p?.street2 || "",
            city: p?.city || "",
            zip: p?.zip || "",
            country_id: p?.country_id || "",
        };
    }

    setMode(mode) {
        this.state.form.mode = mode;
    }

    detailsPayload() {
        const f = this.state.form;
        return {
            customer_id: f.customer?.id || false,
            pickup_id: f.pickup?.id || false,
            delivery_id: f.delivery?.id || false,
            mode: f.mode,
            pickup_mode: f.pickup_mode,
            delivery_mode: f.delivery_mode,
            // our own vehicle goes to the door: the exact address is saved on the contact
            pickup_addr: f.pickup_mode === "collect" && f.pickup ? f.pickup_addr : false,
            delivery_addr: f.delivery_mode === "deliver" && f.delivery ? f.delivery_addr : false,
            direction: f.direction || false,
            pickup_contact: f.pickup_contact || false,
            pickup_phone: f.pickup_phone || false,
            delivery_contact: f.delivery_contact || false,
            delivery_phone: f.delivery_phone || false,
            customs_by: f.customs_by,
            broker_id: f.customs_by === "broker" ? f.broker_id || false : false,
            clearance_point: f.clearance_point || false,
            clearance_port_id: f.clearance_port_id || false,
            customs_fee: f.customs_by === "client" ? 0 : f.customs_fee || 0,
            customs_fee_currency_id: f.customs_fee_currency_id || false,
            customs_cost: f.customs_by === "broker" ? f.customs_cost || 0 : 0,
            customs_cost_currency_id: f.customs_cost_currency_id || false,
            pickup_date: this.toServer(f.pickup_date),
            eta: this.toServer(f.eta),
            customer_budget: f.customer_budget || 0,
            budget_currency_id: f.budget_currency_id || false,
            instructions: f.instructions,
        };
    }

    cargoPayload() {
        return this.state.cargo
            .filter((l) => l.product_id)
            .map((l) => ({
                id: l.id || false,
                product_id: parseInt(l.product_id),
                description: l.description,
                qty: l.qty,
                package_type_id: l.package_type_id ? parseInt(l.package_type_id) : false,
                weight: l.weight,
                volume: l.volume,
                measured: !!l._manual,
            }));
    }

    async createShipment() {
        if (!this.state.form.customer) {
            this.notification.add(_t("Select the customer first."), { type: "warning" });
            return;
        }
        const vals = { ...this.detailsPayload(), cargo: this.cargoPayload() };
        const id = await this.run("freight_console_save", [false, vals], {
            success: _t("Shipment created"),
            reopen: false,
        });
        if (id) {
            await this.openShipment(id);
            await this.reloadSidebar();
        }
    }

    async saveDetails() {
        await this.run("freight_console_save", [this.current.id, this.detailsPayload()], {
            success: _t("Shipment updated"),
        });
    }

    updateCargo(line, key, ev) {
        line[key] = ev.target.value;
        if (key === "product_id" || key === "qty") {
            const product = this.state.boot.commodities.find((p) => p.id === parseInt(line.product_id));
            if (product && (key === "product_id" || !line._manual)) {
                line._manual = false;
                line.weight = +(product.weight * (parseFloat(line.qty) || 0)).toFixed(2);
                line.volume = +(product.volume * (parseFloat(line.qty) || 0)).toFixed(3);
            }
        }
        if (key === "weight" || key === "volume") {
            line._manual = true;
        }
    }

    /** Volume barely matters for a full truck or a single courier van. */
    get volumeOptional() {
        return ["ftl", "last_mile"].includes(this.state.form?.mode);
    }

    /** Air: the higher of actual weight and volumetric weight (167 kg per m³). */
    get chargeableWeight() {
        if (this.state.form?.mode !== "air") {
            return 0;
        }
        const { weight, volume } = this.cargoTotals;
        return Math.max(weight, volume * 167);
    }

    addCargoLine() {
        this.state.cargo.push(emptyCargoLine());
    }

    removeCargoLine(index) {
        this.state.cargo.splice(index, 1);
        if (!this.state.cargo.length) {
            this.state.cargo.push(emptyCargoLine());
        }
    }

    /** Commodities grouped by cargo class, in the order the server sends them. */
    get commodityGroups() {
        const groups = [];
        for (const p of this.state.boot.commodities) {
            let group = groups.at(-1);
            if (!group || group.category !== p.category) {
                group = { category: p.category, items: [] };
                groups.push(group);
            }
            group.items.push(p);
        }
        return groups;
    }

    commodityOf(line) {
        return this.state.boot.commodities.find((p) => this.sameId(line.product_id, p.id));
    }

    packageOf(line) {
        return this.state.boot.package_types.find((p) => this.sameId(line.package_type_id, p.id));
    }

    get cargoTotals() {
        const lines = this.state.cargo.filter((l) => l.product_id);
        return {
            qty: lines.reduce((s, l) => s + (parseFloat(l.qty) || 0), 0),
            weight: lines.reduce((s, l) => s + (parseFloat(l.weight) || 0), 0),
            volume: lines.reduce((s, l) => s + (parseFloat(l.volume) || 0), 0),
        };
    }

    /** Saving the cargo locks it: ask first, then save and lock. */
    saveCargo() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Save and lock the cargo?"),
            body: _t("Once saved, cargo can only be changed with the sales manager's approval. Save and lock?"),
            confirmLabel: _t("Save and lock"),
            confirm: () => this.run("freight_console_save", [this.current.id, { cargo: this.cargoPayload(), lock_cargo: true }], {
                success: _t("Cargo saved and locked"),
            }),
            cancel: () => { },
        });
    }

    get cargoLock() {
        return this.current?.cargo_lock || {};
    }

    get cargoLocked() {
        return ["done", "cancel"].includes(this.current?.state) || !!this.cargoLock.locked;
    }

    /** The form to ask for the unlock (a manager can unlock at once) or to reject the pending request. */
    async cargoUnlockForm(mode) {
        const action = await this.orm.call("stock.picking", "freight_console_cargo_unlock_action", [this.current.id, mode]);
        await this.action.doAction(action, { onClose: () => this.openShipment(this.current.id, { keepStep: true }) });
    }

    get routeLock() {
        return this.current?.route_lock || {};
    }

    /** The route can not be edited: the shipment moved on, or the route is locked and waits for approval. */
    get routeLockedByApproval() {
        return !!this.routeLock.locked;
    }

    async routeUnlockForm(mode) {
        const action = await this.orm.call("stock.picking", "freight_console_route_unlock_action", [this.current.id, mode]);
        await this.action.doAction(action, { onClose: () => this.openShipment(this.current.id, { keepStep: true }) });
    }

    async approveRouteUnlock() {
        await this.run("freight_console_route_approve", [this.current.id], { success: _t("Route unlocked for one edit") });
    }

    async lockRoute() {
        await this.run("freight_console_route_lock", [this.current.id], { success: _t("Route locked") });
    }

    async approveCargoUnlock() {
        await this.run("freight_console_cargo_approve", [this.current.id], { success: _t("Cargo unlocked for one edit") });
    }

    // ------------------------------------------------------------------
    // quotes (purchase.order)
    // ------------------------------------------------------------------
    get quotesOpen() {
        if (this.hasLegs) {
            return this.current.state !== "cancel" && this.current.legs.some((l) => !l.booked);
        }
        return ["draft", "quoting", "booked"].includes(this.current.stage) && this.current.state !== "cancel";
    }

    /** The lowest open price: among the quotes of the same leg (or of the shipment). */
    isBestQuote(quote) {
        const open = this.current.quotes.filter(
            (q) => q.leg_id === quote.leg_id && ["draft", "sent"].includes(q.state) && q.amount > 0
        );
        return open.length > 0 && open.reduce((a, b) => (a.amount <= b.amount ? a : b)).id === quote.id;
    }

    /** Pick who to ask: the shipment, one leg, or (through) the whole journey. */
    async chooseCarriers(leg = false, through = false) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.picker = await this.orm.call("stock.picking", "freight_console_carrier_options", [
                this.current.id,
                leg ? leg.id : false,
                through,
            ]);
        } finally {
            this.state.busy = false;
        }
    }

    closePicker() {
        this.state.picker = null;
    }

    /** A carrier can be ticked unless it already has a request, or needs an override (dangerous goods approval). */
    canPick(carrier) {
        return carrier.can_select !== false && carrier.status !== "asked" && (!carrier.locked || carrier.override);
    }

    togglePicked(carrier) {
        if (this.canPick(carrier)) {
            carrier.selected = !carrier.selected;
        }
    }

    toggleOverride(carrier) {
        carrier.override = !carrier.override;
        carrier.selected = carrier.override;
    }

    get pickedCount() {
        return (this.state.picker?.sections || []).reduce(
            (n, s) => n + s.carriers.filter((c) => c.selected && c.can_select !== false).length,
            0
        );
    }

    /** True when at least one carrier in the picker covers the route (can be ticked). */
    get hasSelectableCarrier() {
        return (this.state.picker?.sections || []).some((s) => s.carriers.some((c) => c.can_select));
    }

    /** Scope of the carrier dropdown of "Record a quote": only carriers covering this route. */
    quoteScope(leg = false, through = false) {
        return { shipment_id: this.current.id, leg_id: leg ? leg.id : false, through };
    }

    async sendPicked() {
        const selections = this.state.picker.sections.map((s) => {
            const chosen = s.carriers.filter((c) => c.selected && c.can_select !== false && c.status !== "asked");
            return {
                leg_id: s.leg_id,
                carrier_ids: chosen.map((c) => c.id),
                override_ids: chosen.filter((c) => c.override).map((c) => c.id),
            };
        });
        await this.run("freight_console_send_requests", [this.current.id, selections], {
            success: _t("Quote requests (RFQs) sent to the chosen carriers"),
        });
        this.state.picker = null;
    }

    async requestQuotes() {
        await this.chooseCarriers();
    }

    setQuoteCarrier(partner) {
        this.state.quoteForm.carrier = partner;
    }

    async addQuote(leg, through = false) {
        const f = this.state.quoteForm;
        if (!f.carrier) {
            this.notification.add(_t("Select a carrier."), { type: "warning" });
            return;
        }
        await this.run(
            "freight_console_add_quote",
            [this.current.id, f.carrier.id, f.amount || 0, f.transit || 0, leg ? leg.id : false, through],
            { success: _t("Carrier quote recorded") }
        );
    }

    // ------------------------------------------------------------------
    // legs of an intermodal shipment (freight.leg)
    // ------------------------------------------------------------------
    resetLegForm() {
        this.state.legForm = { mode: "ftl", origin: false, originPlace: "", originData: false, dest: false, destPlace: "", destData: false, start: "", end: "" };
        this.state.legFormKey++;
    }

    /** The warning for two ends that name the same place (a partner, or a place text read alike). */
    samePlaceWarning(partnerA, labelA, partnerB, labelB, what) {
        const norm = (t) => (t || "").toLowerCase().split(/\s+/).filter(Boolean).join(" ");
        const same = (partnerA && partnerB && partnerA.id === partnerB.id) || (norm(labelA) && norm(labelA) === norm(labelB));
        return same ? _t("%(what)s start and end in the same place (%(place)s). Check the addresses.", { what, place: labelA || labelB }) : "";
    }

    /** The "Add a leg" form, before it is saved. The origin may be left empty: it is where the previous leg ended. */
    get legDraftWarning() {
        const f = this.state.legForm;
        const label = (place, partner) => (place || "").trim() || partner?.city || partner?.name || "";
        return this.samePlaceWarning(f.origin, label(f.originPlace, f.origin), f.dest, label(f.destPlace, f.dest), _t("This leg"));
    }

    /** The pickup and delivery of the cargo, as filled in on the Details step. */
    get shipmentPlaceWarning() {
        const f = this.state.form;
        const label = (p) => p?.city || p?.name || "";
        return this.samePlaceWarning(f.pickup, label(f.pickup), f.delivery, label(f.delivery), _t("The cargo"));
    }

    /** True when the "Add a leg" form holds something that was not saved yet. */
    get legDraftFilled() {
        const f = this.state.legForm;
        return !!(f.origin || f.dest || (f.originPlace || "").trim() || (f.destPlace || "").trim() || f.start || f.end);
    }

    /** Save what is typed but not saved yet on the Legs step, so no leg is lost when moving on. */
    async commitLegs() {
        await this.flushLegPlace();
        if (this.legsEditable && this.legDraftFilled) {
            await this.addLeg();
        }
    }

    /** The Save button of a leg: its fields save as they change; this also saves a place still being typed. */
    async saveLeg(leg) {
        await this.flushLegPlace(true);
        this.notification.add(_t("%s saved", leg.name), { type: "success" });
    }

    async addLeg() {
        const f = this.state.legForm;
        const vals = {
            mode: f.mode,
            dest_id: f.dest ? f.dest.id : false,
            dest_place: (f.destPlace || "").trim(),
            planned_start: this.toServer(f.start),
            planned_end: this.toServer(f.end),
        };
        // left empty, the origin is where the previous leg ended
        if (f.origin) {
            vals.origin_id = f.origin.id;
        }
        if ((f.originPlace || "").trim()) {
            vals.origin_place = f.originPlace.trim();
        }
        if (f.originData) {
            vals.origin_place_data = f.originData;
        }
        if (f.destData) {
            vals.dest_place_data = f.destData;
        }
        await this.run("freight_console_save_leg", [this.current.id, false, vals], { success: _t("Leg added") });
        this.resetLegForm();
    }

    /** One field of a leg, saved as soon as it changes. */
    async saveLegField(leg, field, value) {
        await this.run("freight_console_save_leg", [this.current.id, leg.id, { [field]: value }], {
            success: _t("%s saved", leg.name),
        });
    }

    /** A place typed or picked for a leg: a picked place is saved at once (it also gives the partner), typing waits. */
    setLegPlace(leg, side, text, place) {
        this.pendingLegPlace = { leg, side, text, place };
        if (place) {
            return this.flushLegPlace();
        }
        this.debouncedLegPlace();
    }

    async flushLegPlace(quiet = false) {
        const pending = this.pendingLegPlace;
        this.pendingLegPlace = null;
        if (!pending) {
            return;
        }
        const { leg, side, text, place } = pending;
        const current = side === "origin" ? leg.origin_place : leg.dest_place;
        if (!place && (text || "").trim() === (current || "")) {
            return;
        }
        const vals = { [`${side}_place`]: (text || "").trim() };
        if (place) {
            vals[`${side}_place_data`] = place;
        }
        await this.run("freight_console_save_leg", [this.current.id, leg.id, vals], {
            success: quiet ? undefined : _t("%s saved", leg.name),
        });
    }

    removeLeg(leg) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove %s?", leg.name),
            body: _t("Its open carrier quotes are cancelled."),
            confirmLabel: _t("Remove leg"),
            confirm: () => this.run("freight_console_remove_leg", [this.current.id, leg.id], { success: _t("Leg removed") }),
            cancel: () => { },
        });
    }

    /** The leg cannot start before the one before it has arrived. */
    legBlocked(leg) {
        return !!leg.blocked_by && ["picked_up", "in_transit", "out_for_delivery", "delivered"].includes(leg.next_stage);
    }

    advanceLeg(leg) {
        const isLast = leg.id === this.current.legs.at(-1).id;
        const run = () =>
            this.run("freight_console_leg_stage", [this.current.id, leg.id], {
                success: _t("%(leg)s: %(status)s", { leg: leg.name, status: leg.next_label }),
            });
        if (leg.next_stage === "delivered" && isLast) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Confirm delivery"),
                body: _t("This is the last leg: the transfer will be validated and the delivery date recorded."),
                confirmLabel: _t("Mark delivered"),
                confirm: run,
                cancel: () => { },
            });
            return;
        }
        return run();
    }

    async requestLegQuotes(leg) {
        await this.chooseCarriers(leg);
    }

    startLegQuote(leg) {
        this.state.quoteLeg = this.state.quoteLeg === leg.id ? false : leg.id;
        this.state.quoteForm = { carrier: false, amount: "", transit: "" };
    }

    async createThroughBill() {
        const through = this.current.billing.through;
        await this.run("freight_console_carrier_bill", [this.current.id, through.cost, through.quote_id], {
            success: _t("Carrier bill created for the whole shipment"),
        });
    }

    async createLegBill(leg) {
        await this.run("freight_console_carrier_bill", [this.current.id, leg.cost, leg.booked_quote_id], {
            success: _t("Carrier bill created for %s", leg.name),
        });
    }

    get throughQuotes() {
        return this.current.quotes.filter((q) => !q.leg_id);
    }

    async requestThroughQuotes() {
        await this.chooseCarriers(false, true);
    }

    startThroughQuote() {
        this.state.quoteLeg = this.state.quoteLeg === "through" ? false : "through";
        this.state.quoteForm = { carrier: false, amount: "", transit: "" };
    }

    /** Book an offer: the whole-shipment one, the leg-by-leg one, or (no kind) the one with the best margin. */
    async bookOption(kind) {
        await this.run("freight_console_book_option", [this.current.id, kind || false], {
            success: this.current.can_book_now ? _t("Offer booked") : _t("Offer selected for the customer"),
        });
    }

    startEditQuote(quote) {
        this.state.editQuote = {
            id: quote.id,
            amount: String(quote.amount || ""),
            currency_id: quote.currency_id,
            transit: String(quote.transit || ""),
        };
    }

    absDays(value) {
        return value < 0 ? -value : value;
    }

    /** The margin of a quote as a percentage of its cost, rounded to one decimal; empty when there is no margin. */
    marginPct(quote) {
        return quote.margin ? Math.round(quote.margin_pct * 10) / 10 : "";
    }

    /** Margin and extra lead time typed on the quote line itself: saved when the field is left. */
    async saveQuoteLine(quote, ev) {
        const row = ev.target.closest(".o_fc_quote_line");
        const margin = row.querySelector(".o_fc_line_margin").value;
        const pct = row.querySelector(".o_fc_line_pct").value;
        const lead = row.querySelector(".o_fc_line_lead").value;
        const mcur = row.querySelector(".o_fc_line_mcur").value;
        const curChanged = String(mcur) !== String(quote.margin_currency_id || quote.budget_currency_id || this.state.boot.currency_id);
        const pctChanged = String(pct || "") !== String(this.marginPct(quote));
        const marginChanged = String(margin || "") !== String(quote.margin || "");
        const leadChanged = String(lead || "") !== String(quote.sales_lead || "");
        if (!pctChanged && !marginChanged && !leadChanged && !curChanged) {
            return;
        }
        // the box that was just edited wins: a typed % sets the margin, a typed amount sets the %
        const byPct = pctChanged && !marginChanged;
        await this.run("freight_console_update_quote", [quote.id, quote.amount || 0, null, margin || 0, byPct ? pct || 0 : null, lead || 0, null, curChanged ? mcur : null], {
            success: _t("Quote updated"),
        });
    }

    async addSurcharge(ev) {
        const row = ev.target.closest(".o_fc_surcharge_add");
        const product = row.querySelector("select").value;
        const amount = row.querySelector("input").value;
        const currency = row.querySelector(".o_fc_surcharge_cur").value;
        await this.run("freight_console_add_surcharge", [this.current.id, product || false, amount || 0, currency || null], {
            success: _t("Surcharge added"),
        });
    }

    async savePayment(ev) {
        const row = ev.target.closest(".o_fc_payment");
        const option = row.querySelector("select").value;
        const pct = row.querySelector("input");
        await this.run(
            "freight_console_save",
            [this.current.id, { payment_option: option, advance_percent: pct ? pct.value || 0 : undefined }],
            { success: _t("Payment terms saved") }
        );
    }

    async removeSurcharge(surcharge) {
        await this.run("freight_console_remove_surcharge", [surcharge.id], { success: _t("Surcharge removed") });
    }

    /** Small text under an amount in another currency: what it is in the company currency. */
    companyHint(amount, currencyId) {
        const boot = this.state.boot;
        const id = parseInt(currencyId) || boot.currency_id;
        const value = parseFloat(amount);
        if (!value || id === boot.currency_id) {
            return "";
        }
        const rate = boot.currencies.find((c) => c.id === id)?.rate;
        return rate ? "≈ " + formatCurrency(value / rate, boot.currency_id) + " in company currency" : "";
    }

    currencySymbol(id) {
        const cur = this.state.boot.currencies.find((c) => c.id === parseInt(id || this.state.boot.currency_id));
        return cur?.symbol || cur?.name || "";
    }

    currencyName(id) {
        return this.state.boot.currencies.find((c) => c.id === parseInt(id))?.name || "";
    }

    /** A broker bills in its own currency: offer it for the broker's cost. */
    onBrokerChange(brokerId) {
        const broker = this.state.boot.brokers.find((b) => b.id === parseInt(brokerId));
        if (broker?.currency_id) {
            this.state.form.customs_cost_currency_id = broker.currency_id;
        }
    }

    get clearancePorts() {
        const results = [...(this.state.portPicker?.results || [])];
        const saved = this.state.form?.clearance_port;
        const allowed = this.state.boot?.clearance_port_types?.[this.state.form?.clearance_point];
        if (saved && saved.id && (!allowed || allowed.includes(saved.port_type))) {
            if (!results.some((p) => p.id === saved.id)) {
                results.unshift(saved);
            }
        }
        return results;
    }

    clearanceCountryId() {
        const f = this.state.form || {};
        const companyCountry = this.state.boot?.company_country_id || false;
        const deliveryCountry = f.delivery_addr?.country_id || f.delivery?.country_id || false;
        const pickupCountry = f.pickup_addr?.country_id || f.pickup?.country_id || false;
        if (companyCountry && deliveryCountry && String(deliveryCountry) === String(companyCountry)) {
            return deliveryCountry;
        }
        return pickupCountry || deliveryCountry || false;
    }

    async fetchClearancePorts() {
        this.state.portPicker.loading = true;
        try {
            const results = await this.orm.call("stock.picking", "console_search_ports", [], {
                point: this.state.form?.clearance_point || false,
                query: this.state.portPicker.term || "",
                country_id: this.clearanceCountryId(),
                limit: 30,
            });
            this.state.portPicker.results = results;
        } finally {
            this.state.portPicker.loading = false;
        }
    }

    onPortFocus() {
        this.state.portPicker.open = true;
        this.state.portPicker.term = "";
        this.fetchClearancePorts();
    }

    onPortInput(ev) {
        this.state.portPicker.term = ev.target.value;
        this.state.portPicker.open = true;
        this.searchPorts();
    }

    onPortBlur() {
        setTimeout(() => {
            this.state.portPicker.open = false;
        }, 150);
    }

    selectClearancePort(port) {
        this.state.form.clearance_port_id = port.id;
        this.state.form.clearance_port = port;
        this.state.portPicker.open = false;
        this.state.portPicker.term = "";
    }

    clearClearancePort() {
        this.state.form.clearance_port_id = "";
        this.state.form.clearance_port = null;
    }

    onClearancePointChange() {
        const pt = this.state.form?.clearance_point;
        const allowed = this.state.boot?.clearance_port_types?.[pt];
        const saved = this.state.form?.clearance_port;
        if (allowed && saved && !allowed.includes(saved.port_type)) {
            this.clearClearancePort();
        }
        if (this.state.portPicker.open) {
            this.fetchClearancePorts();
        }
    }

    async setQuoteCurrency(currencyId) {
        await this.run("action_freight_set_quote_currency", [[this.current.id], parseInt(currencyId)], {
            success: _t("Quotation currency changed"),
        });
    }

    async saveQuote() {
        const q = this.state.editQuote;
        await this.run("freight_console_update_quote", [q.id, q.amount || 0, q.transit || 0, null, null, null, q.currency_id], {
            success: _t("Quote updated"),
        });
    }

    /** Before the customer accepts, a quote is only selected: the carrier is booked after the acceptance. */
    async selectQuote(quote) {
        await this.run("freight_console_select_quote", [quote.id], {
            success: _t("%s selected for the customer", quote.carrier),
        });
    }

    /** One click: select the carrier the customer chose on the options page. */
    async selectChosenCarrier() {
        await this.run("freight_console_select_chosen", [this.current.id], {
            success: _t("%s selected for the customer", this.current.options_choice.carrier),
        });
    }

    bookQuote(quote) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Book %s?", quote.carrier),
            body: _t(
                "The quote of %(amount)s becomes a confirmed purchase order and the other open quotes are cancelled.",
                { amount: this.money(quote.amount) }
            ),
            confirmLabel: _t("Book carrier"),
            confirm: async () => {
                await this.run("freight_console_book_quote", [quote.id], {
                    success: _t("%s booked", quote.carrier),
                });
            },
            cancel: () => { },
        });
    }

    async cancelQuote(quote) {
        await this.run("freight_console_cancel_quote", [quote.id], { success: _t("Quote declined") });
    }

    async sendRfq(quote) {
        const action = await this.orm.call("purchase.order", "action_rfq_send", [[quote.id]]);
        this.action.doAction(action, { onClose: () => this.openShipment(this.current.id, { keepStep: true }) });
    }

    // ------------------------------------------------------------------
    // dispatch
    // ------------------------------------------------------------------
    async setStage(stage) {
        const run = () =>
            this.run("freight_console_set_stage", [this.current.id, stage], {
                success: _t("Status: %s", DISPATCH_FLOW.find((d) => d.stage === stage)?.label || stage),
            });
        const outstanding = this.current.docs_outstanding || [];
        if (stage === "confirmed" && outstanding.length) {
            // the papers are due before the pickup: warn now, the carrier can still be confirmed
            this.dialog.add(ConfirmationDialog, {
                title: _t("Customer documents missing"),
                body: _t("The pickup cannot start until these are uploaded and verified: %s. Confirm the carrier anyway?", outstanding.join("; ")),
                confirmLabel: _t("Confirm carrier"),
                confirm: run,
                cancel: () => { },
            });
            return;
        }
        if (stage === "delivered") {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Confirm delivery"),
                body: _t("The transfer will be validated and the delivery date recorded."),
                confirmLabel: _t("Mark delivered"),
                confirm: run,
                cancel: () => { },
            });
            return;
        }
        await run();
    }

    get nextDispatch() {
        const order = DISPATCH_FLOW.map((d) => d.stage);
        const index = order.indexOf(this.current.stage);
        return index >= 0 ? DISPATCH_FLOW[index + 1] : false;
    }

    /** Saved as soon as the field is left: no separate button. */
    async saveTrackingRef(value) {
        const ref = (value || "").trim();
        if (ref === (this.current.tracking_ref || "")) {
            return;
        }
        await this.run("freight_console_save", [this.current.id, { tracking_ref: ref }], {
            success: _t("%s saved", this.modeInfo.ref),
        });
    }

    cancelShipment() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Cancel %s?", this.current.name),
            body: _t("The transfer and all open carrier quotes will be cancelled."),
            confirmLabel: _t("Cancel shipment"),
            confirm: () => this.run("freight_console_cancel", [this.current.id], { success: _t("Shipment cancelled") }),
            cancel: () => { },
        });
    }

    // ------------------------------------------------------------------
    // documents
    // ------------------------------------------------------------------
    pickFile(kind) {
        const input = document.createElement("input");
        input.type = "file";
        input.accept = ".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff";
        input.onchange = () => {
            const file = input.files[0];
            if (!file) {
                return;
            }
            const reader = new FileReader();
            reader.onload = async () => {
                const data = reader.result.split(",")[1];
                await this.run("freight_console_upload", [this.current.id, kind, file.name, data], {
                    success: _t("%s uploaded", file.name),
                });
            };
            reader.readAsDataURL(file);
        };
        input.click();
    }

    /** The cards of the Documents step: the air waybill only shows on shipments that fly, the bill of lading
     * (called after the mode: lorry receipt, rail waybill...) not on those that only fly. */
    get docCards() {
        // an intermodal journey calls it after its first leg that is not a flight
        const mode = this.current.mode === "intermodal"
            ? this.current.legs?.find((leg) => leg.mode !== "air")?.mode
            : this.current.mode;
        return DOCS.filter((doc) => !["bol", "awb"].includes(doc.key) || this.current.documents[doc.key]?.status !== "na").map(
            (doc) => (doc.key === "bol" && BOL_BY_MODE[mode] ? { ...doc, ...BOL_BY_MODE[mode] } : doc)
        );
    }

    async removeFile(kind) {
        await this.run("freight_console_upload", [this.current.id, kind, false, false], {
            success: _t("Document removed"),
        });
    }

    downloadFile(kind) {
        const field = { bol: "freight_bol_file", awb: "freight_awb_file", pod: "freight_pod_file", customs: "freight_customs_file", dgd: "freight_dgd_file", dgun: "freight_dgun_file", dgpack: "freight_dgpack_file" }[kind];
        const name = { bol: "freight_bol_filename", awb: "freight_awb_filename", pod: "freight_pod_filename", customs: "freight_customs_filename", dgd: "freight_dgd_filename", dgun: "freight_dgun_filename", dgpack: "freight_dgpack_filename" }[kind];
        window.open(
            `/web/content/stock.picking/${this.current.id}/${field}?download=true&filename_field=${name}`,
            "_blank"
        );
    }

    uploadCustomerDoc(kind) {
        this.cancelRejectCustomerDoc();
        const input = document.createElement("input");
        input.type = "file";
        input.accept = ".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff";
        input.onchange = () => {
            const file = input.files[0];
            if (!file) {
                return;
            }
            const reader = new FileReader();
            reader.onload = async () => {
                const data = reader.result.split(",")[1];
                await this.run("freight_console_customer_doc_upload", [this.current.id, kind, file.name, data], {
                    success: _t("%s uploaded", file.name),
                });
            };
            reader.readAsDataURL(file);
        };
        input.click();
    }

    downloadCustomerDoc(doc) {
        window.open(
            `/web/content/stock.picking/${this.current.id}/${doc.file_field}?download=true&filename_field=${doc.filename_field}`,
            "_blank"
        );
    }

    async verifyCustomerDoc(kind) {
        this.cancelRejectCustomerDoc();
        await this.run("freight_console_customer_doc_verify", [this.current.id, kind, true, false], {
            success: _t("Document verified"),
        });
    }

    startRejectCustomerDoc(doc) {
        this.state.rejectingCustomerDoc = { kind: doc.kind, reason: doc.reason || "" };
    }

    cancelRejectCustomerDoc() {
        this.state.rejectingCustomerDoc = { kind: null, reason: "" };
    }

    async saveRejectCustomerDoc(kind) {
        const reason = (this.state.rejectingCustomerDoc.reason || "").trim();
        if (!reason) {
            this.notification.add(_t("Please enter a reason for marking this document not verified."), {
                type: "warning",
            });
            return;
        }
        await this.run("freight_console_customer_doc_verify", [this.current.id, kind, false, reason], {
            success: _t("Document marked not verified"),
        });
        this.cancelRejectCustomerDoc();
    }

    async saveDocsDueDate(dueDate) {
        await this.run("freight_console_set_docs_due_date", [this.current.id, dueDate || false], {
            success: _t("Documents due date updated"),
        });
    }

    // ------------------------------------------------------------------
    // billing (sale.order / account.move)
    // ------------------------------------------------------------------
    /** Lowest open carrier offer: the floor for the customer price. */
    get carrierBooked() {
        // the customer is quoted from the selected carrier rate; the carrier itself is booked after acceptance
        return !!this.current.fully_selected;
    }

    get orderTone() {
        return { draft: "planning", sent: "moving", sale: "delivered" }[this.current.billing.order?.state] || "planning";
    }

    get orderStatusLabel() {
        return { draft: _t("Not sent"), sent: _t("Sent, waiting for OK"), sale: _t("Accepted") }[this.current.billing.order?.state] || "";
    }

    /** Margin % and price stay in step: editing one recomputes the other from the carrier cost. */
    setMargin(value) {
        this.state.marginInput = value;
        const cost = this.current?.billing.cost || 0;
        const pct = parseFloat(value);
        if (cost && !isNaN(pct)) {
            this.state.priceInput = String(Math.round(cost * (1 + pct / 100) * 100) / 100);
        }
    }

    setPrice(value) {
        this.state.priceInput = value;
        const cost = this.current?.billing.cost || 0;
        const price = parseFloat(value);
        this.state.marginInput = cost && !isNaN(price) ? String(Math.round(((price - cost) / cost) * 1000) / 10) : "";
    }

    async sendCustomerQuote() {
        const orderId = this.current.billing.order?.id;
        if (!orderId) {
            return;
        }
        const action = await this.orm.call("sale.order", "action_quotation_send", [[orderId]]);
        await this.action.doAction(action, {
            onClose: () => this.current && this.openShipment(this.current.id, { keepStep: true }),
        });
    }

    get orderEditable() {
        const order = this.current.billing.order;
        return !order || ["draft", "sent"].includes(order.state);
    }

    async saveCustomerPrice() {
        await this.run("freight_console_customer_quote", [this.current.id, this.state.priceInput || 0], {
            success: _t("Customer quote saved"),
        });
    }

    async addCharge() {
        const f = this.state.chargeForm;
        if (!f.product_id) {
            this.notification.add(_t("Choose a charge."), { type: "warning" });
            return;
        }
        await this.run("freight_console_add_charge", [this.current.id, parseInt(f.product_id), f.price || 0, f.qty || 1], {
            success: _t("Charge added"),
        });
        this.state.chargeForm = { product_id: "", price: "", qty: 1 };
    }

    async removeCharge(line) {
        await this.run("freight_console_remove_charge", [this.current.id, line.id], { success: _t("Charge removed") });
    }

    async confirmOrder() {
        const res = await this.run("freight_console_confirm_order", [this.current.id], {
            success: _t("Customer accepted: order confirmed"),
        });
        if (res) {
            this.state.step = "dispatch";
        }
    }

    async createInvoice() {
        await this.run("freight_console_invoice", [this.current.id, true], { success: _t("Customer invoice posted") });
    }

    async createBrokerBill() {
        await this.run("freight_console_broker_bill", [this.current.id], { success: _t("Broker bill recorded") });
    }

    async createBill() {
        await this.run("freight_console_carrier_bill", [this.current.id, this.state.billAmount], {
            success: _t("Carrier bill created"),
        });
    }

    async postMove(move) {
        await this.run("freight_console_post_move", [move.id], { success: _t("%s posted", move.name) });
    }

    async registerPayment(move) {
        const data = await this.orm.call("stock.picking", "freight_console_payment_options", [move.id]);
        this.state.panel = {
            type: "payment", title: _t("Register payment"), data,
            form: {
                journal_id: data.journals[0]?.id || "", amount: String(data.residual), date: data.date, memo: data.memo,
            },
        };
    }

    toggleFormList(list, id) {
        const i = list.indexOf(id);
        if (i >= 0) {
            list.splice(i, 1);
        } else {
            list.push(id);
        }
    }

    addCoveredCountry(ev) {
        const id = parseInt(ev.target.value);
        const list = this.state.panel.form.country_ids;
        if (id && !list.includes(id)) {
            list.push(id);
        }
        ev.target.value = "";
    }

    /** The carrier's DG licence copy: read as base64 and kept on the carrier. */
    pickLicenseFile(ev) {
        const file = ev.target.files[0];
        if (!file) {
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            this.state.panel.form.dg_license_file = reader.result.split(",")[1];
            this.state.panel.form.dg_license_filename = file.name;
        };
        reader.readAsDataURL(file);
    }

    countryName(id) {
        return this.state.boot.countries.find((c) => c.id === id)?.name || "";
    }

    // ------------------------------------------------------------------
    // dangerous goods: declaration, permits, carrier acceptance
    // ------------------------------------------------------------------
    get dgForm() {
        const dg = this.current.dg;
        if (this.state.dgForm?.shipment !== this.current.id) {
            this.state.dgForm = { shipment: this.current.id, signer: dg.signer, cert: dg.cert, cert_expiry: dg.cert_expiry, date: dg.date };
        }
        return this.state.dgForm;
    }

    async saveDeclaration() {
        const f = this.dgForm;
        await this.run("freight_console_save_dg", [this.current.id, f], { success: _t("Declaration saved") });
        this.state.dgForm = null;
    }

    async addPermit() {
        const f = this.state.permitForm;
        await this.run("freight_console_add_permit", [this.current.id, f.kind, f.number, f.expiry || false], {
            success: _t("Permit added"),
        });
        this.state.permitForm = { kind: "peso", number: "", expiry: "" };
    }

    async removePermit(permit) {
        await this.run("freight_console_remove_permit", [permit.id], { success: _t("Permit removed") });
    }

    async setAcceptance(quote, status) {
        await this.run("freight_console_dg_acceptance", [quote.id, status, ""], {
            success: status === "refused" ? _t("Marked as refused by the carrier") : _t("Carrier acceptance updated"),
        });
    }

    closePanel() {
        this.state.panel = null;
    }

    async savePanel() {
        const p = this.state.panel;
        if (!p || this.state.busy) {
            return;
        }
        if (p.type === "partner") {
            if (!p.form.name.trim()) {
                this.notification.add(_t("A name is required."), { type: "warning" });
                return;
            }
            const f = p.form;
            if (p.kind === "carrier" && f.dg_approved && !(f.dg_license_number && f.dg_license_expiry && f.dg_license_file)) {
                this.notification.add(
                    _t("A carrier approved for dangerous goods needs its licence number, expiry date and a copy of the licence."),
                    { type: "warning" }
                );
                return;
            }
            const partner = await this.run("freight_console_save_partner", [p.kind, p.form], {
                success: _t("%s created", p.form.name),
                reopen: false,
            });
            if (partner) {
                this.state.panel = null;
                this.state.boot = await this.orm.call("stock.picking", "freight_console_bootstrap", []);
                await this.reloadSidebar();
            }
            return;
        }
        const done = await this.run(
            "freight_console_register_payment",
            [p.data.move_id, p.form.journal_id, p.form.amount, p.form.date, p.form.memo],
            { success: _t("Payment registered"), reopen: false }
        );
        if (done) {
            this.state.panel = null;
            if (this.current) {
                await this.openShipment(this.current.id, { keepStep: true });
            }
            await this.reloadSidebar();
        }
    }

    // ------------------------------------------------------------------
    // misc
    // ------------------------------------------------------------------
    /** Tracking-number wording for the mode being edited. */
    get modeInfo() {
        return modeInfo(this.state.form?.mode);
    }

    openRecord(model, id) {
        this.action.doAction(
            { type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]] },
            { onClose: () => this.current && this.openShipment(this.current.id, { keepStep: true }) }
        );
    }

    openBackend() {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "stock.picking",
                res_id: this.current.id,
                views: [[false, "form"]],
                context: { freight_shipment: true, form_view_ref: "freight_management_system.view_freight_shipment_form" },
            },
            { onClose: () => this.openShipment(this.current.id, { keepStep: true }) }
        );
    }
}

registry.category("actions").add("freight_management_system.console", FreightConsole);
