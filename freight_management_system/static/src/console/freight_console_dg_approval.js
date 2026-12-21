import { proxy } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { FreightConsole } from "./freight_console";

const REASON_MIN = 10;
const REASON_MAX = 1000;
const REASON_CHIPS = [
    _t("Illegible"), _t("Expired"), _t("Wrong UN number"), _t("Missing pages or sections"), _t("Wrong document"), _t("Other"),
];

patch(FreightConsole.prototype, {
    setup() {
        super.setup(...arguments);
        // reject: the box under a row {type: "line"|"paper", id, text, request}; history: papers whose versions are open;
        // dialog: "Request papers from customer"
        this.dgUi = proxy({ reject: null, history: {}, dialog: null });
        this.DG_CHIPS = REASON_CHIPS;
        this.DG_REASON_MAX = REASON_MAX;
    },

    /** The review queue sits next to "Documents to verify", for those who review dangerous goods. */
    get queues() {
        const queues = super.queues;
        if (!this.state.boot?.can_review_dg) {
            return queues;
        }
        const queue = {
            key: "dg_review", label: _t("DG to review"), icon: "warning", step: "cargo",
            action: _t("Review"), empty: _t("No dangerous goods are waiting for review."),
            count: this.state.home?.counts?.dg_review || 0,
        };
        const at = queues.findIndex((q) => q.key === "verify");
        queues.splice(at < 0 ? queues.length - 1 : at + 1, 0, queue);
        return queues;
    },

    // ------------------------------------------------------------------
    // approve, reject (with the reason) and undo: a line, or one paper
    // ------------------------------------------------------------------
    dgIsRejecting(type, id) {
        const box = this.dgUi.reject;
        return !!box && box.type === type && box.id === id;
    },

    dgStartReject(type, id) {
        this.dgUi.reject = { type, id, text: "", request: true };
    },

    dgCancelReject() {
        this.dgUi.reject = null;
    },

    /** A chip fills the box; the text stays editable. */
    dgPickChip(chip) {
        this.dgUi.reject.text = chip === _t("Other") ? "" : chip;
    },

    get dgReasonLength() {
        return (this.dgUi.reject?.text || "").trim().length;
    },

    get dgReasonValid() {
        return this.dgReasonLength >= REASON_MIN && (this.dgUi.reject?.text || "").length <= REASON_MAX;
    },

    async dgConfirmReject() {
        const box = this.dgUi.reject;
        if (!box || !this.dgReasonValid) {
            return;
        }
        const [method, success] = box.type === "line"
            ? ["freight_console_dg_line_reject", _t("Dangerous goods rejected")]
            : ["freight_console_dg_paper_reject", _t("Paper rejected")];
        const done = await this.run(method, [this.current.id, box.id, box.text.trim(), box.request], { success });
        if (done) {
            this.dgUi.reject = null;
        }
    },

    async dgApproveLine(line) {
        await this.run("freight_console_dg_line_approve", [this.current.id, line.id], { success: _t("Line approved") });
    },

    async dgUndoLine(line) {
        await this.run("freight_console_dg_line_undo", [this.current.id, line.id], { success: _t("Decision taken back") });
    },

    async dgApprovePaper(doc) {
        await this.run("freight_console_dg_paper_approve", [this.current.id, doc.id], { success: _t("Paper approved") });
    },

    async dgUndoPaper(doc) {
        await this.run("freight_console_dg_paper_undo", [this.current.id, doc.id], { success: _t("Decision taken back") });
    },

    dgToggleHistory(doc) {
        this.dgUi.history[doc.id] = !this.dgUi.history[doc.id];
    },

    // ------------------------------------------------------------------
    // files
    // ------------------------------------------------------------------
    /** Pick a file and send it with the given server method. */
    dgPick(method, args, done) {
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
                await this.run(method, [this.current.id, ...args, file.name, data], { success: done(file.name) });
            };
            reader.readAsDataURL(file);
        };
        input.click();
    },

    dgUploadDoc(doc) {
        const done = (name) => _t("%s uploaded", name);
        if (doc.kind === "sds") {
            this.dgPick("freight_console_dg_sds_upload", [doc.move_id], done);
        } else {
            this.dgPick("freight_console_dg_doc_upload", [doc.kind], done);
        }
    },

    async dgRemoveDoc(doc) {
        const success = _t("Document removed");
        if (doc.kind === "sds") {
            await this.run("freight_console_dg_sds_upload", [this.current.id, doc.move_id, false, false], { success });
        } else {
            await this.run("freight_console_dg_doc_upload", [this.current.id, doc.kind, false, false], { success });
        }
    },

    dgDownloadVersion(version) {
        window.open(`/web/content/freight.dg.paper.version/${version.id}/file?download=true`, "_blank");
    },

    // ------------------------------------------------------------------
    // "Request papers from customer"
    // ------------------------------------------------------------------
    async dgOpenRequest() {
        const options = await this.orm.call("stock.picking", "freight_console_dg_link_options", [this.current.id]);
        this.dgUi.dialog = {
            email: options.email, message: "", days: options.default_days, daysOptions: options.days,
            papers: options.papers.map((p) => ({ ...p })), links: options.links, link: null, busy: false,
        };
    },

    dgCloseRequest() {
        this.dgUi.dialog = null;
    },

    /** Any change after the link was made means a new link is needed (the old one is not changed). */
    dgDialogChanged() {
        if (this.dgUi.dialog) {
            this.dgUi.dialog.link = null;
        }
    },

    get dgDialogReady() {
        const d = this.dgUi.dialog;
        return !!d && !d.busy && d.papers.some((p) => p.checked);
    },

    async dgEnsureLink() {
        const d = this.dgUi.dialog;
        if (d.link) {
            return d.link;
        }
        d.link = await this.orm.call("stock.picking", "freight_console_dg_link_create", [
            this.current.id, d.papers.filter((p) => p.checked).map((p) => p.id), d.email, d.message, d.days,
        ]);
        return d.link;
    },

    async dgRefreshLinks() {
        const options = await this.orm.call("stock.picking", "freight_console_dg_link_options", [this.current.id]);
        this.dgUi.dialog.links = options.links;
    },

    async dgCopyLink() {
        const d = this.dgUi.dialog;
        d.busy = true;
        try {
            const link = await this.dgEnsureLink();
            try {
                await browser.navigator.clipboard.writeText(link.url);
                this.notification.add(_t("Link copied. It works once, until %s.", this.dayTime(link.expires)), { type: "success" });
            } catch {
                window.prompt(_t("Copy this link"), link.url);
            }
            await this.dgRefreshLinks();
        } finally {
            d.busy = false;
        }
    },

    async dgSendLink() {
        const d = this.dgUi.dialog;
        if (!(d.email || "").trim()) {
            this.notification.add(_t("Enter the customer's e-mail address."), { type: "warning" });
            return;
        }
        d.busy = true;
        try {
            const link = await this.dgEnsureLink();
            await this.orm.call("stock.picking", "freight_console_dg_link_send", [this.current.id, link.id, link.token]);
            this.notification.add(_t("E-mail sent to %s", d.email), { type: "success" });
            await this.dgRefreshLinks();
        } finally {
            d.busy = false;
        }
    },

    async dgRevokeLink(link) {
        await this.orm.call("stock.picking", "freight_console_dg_link_revoke", [this.current.id, link.id]);
        if (this.dgUi.dialog.link?.id === link.id) {
            this.dgUi.dialog.link = null;
        }
        await this.dgRefreshLinks();
        this.notification.add(_t("Link revoked"), { type: "success" });
    },
});
