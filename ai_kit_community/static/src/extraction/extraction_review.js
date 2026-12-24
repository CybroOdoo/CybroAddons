import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { REVIEW_TAG } from "./extraction_upload";

const NUMBER_TYPES = ["integer", "float", "monetary"];

/**
 * Second step of document reading: the document on one side, what AI read on
 * the other. The record is created only when the user confirms.
 */
export class ExtractionReview extends Component {
    static template = "ai_kit_community.ExtractionReview";
    static components = { RecordSelector };

    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.extractionId = this.props.action.params?.extraction_id || this.props.action.context?.active_id;
        this.state = proxy({ review: null, values: {}, lines: [], isBusy: false, error: "" });
        onWillStart(async () => {
            if (!this.extractionId) {
                return;
            }
            this.setReview(await this.orm.call("ai.kit.extraction", "get_review", [[this.extractionId]]));
            if (this.state.review.state === "draft") {
                // Not awaited: the page shows the document while it is being read.
                this.read();
            }
        });
    }

    setReview(review) {
        this.state.review = review;
        this.state.values = Object.fromEntries(
            review.columns.map((column) => [column.name, review.cells[column.name]?.value ?? false])
        );
        this.state.lines = review.lines.map((line) =>
            Object.fromEntries(review.line_columns.map((column) => [column.name, line[column.name]?.value ?? false]))
        );
    }

    async call(method, args = [], kwargs = {}) {
        this.state.isBusy = true;
        this.state.error = "";
        try {
            return await this.orm.call("ai.kit.extraction", method, [[this.extractionId], ...args], kwargs);
        } catch (error) {
            this.state.error = error?.data?.message || _t("Something went wrong. Try again.");
            return null;
        } finally {
            this.state.isBusy = false;
        }
    }

    async read() {
        const review = await this.call("action_extract");
        if (review) {
            this.setReview(review);
        }
    }

    isReviewable() {
        return this.state.review?.state === "extracted";
    }

    cell(column) {
        return this.state.review.cells[column.name] || { confidence: 0, note: "", display: "" };
    }

    /** A field needs a second look when the model was unsure or the value could not be matched. */
    needsCheck(column) {
        const cell = this.cell(column);
        return Boolean(cell.note) || (cell.display !== "" && cell.confidence < this.state.review.low_confidence);
    }

    countToCheck() {
        return this.state.review.columns.filter((column) => this.needsCheck(column)).length;
    }

    confidenceLabel(column) {
        return _t("%s%% sure", Math.round(this.cell(column).confidence * 100));
    }

    inputType(column) {
        if (NUMBER_TYPES.includes(column.type)) {
            return "number";
        }
        return { date: "date", datetime: "datetime-local" }[column.type] || "text";
    }

    inputValue(column, values) {
        const value = values[column.name];
        if (value === false || value === null || value === undefined) {
            return "";
        }
        return column.type === "datetime" ? String(value).replace(" ", "T").slice(0, 16) : value;
    }

    setValue(column, values, ev) {
        const target = ev.target;
        if (column.type === "boolean") {
            values[column.name] = target.checked;
        } else if (NUMBER_TYPES.includes(column.type)) {
            values[column.name] = target.value === "" ? false : Number(target.value);
        } else if (column.type === "datetime") {
            values[column.name] = target.value ? `${target.value.replace("T", " ")}:00`.slice(0, 19) : false;
        } else {
            values[column.name] = target.value || false;
        }
    }

    addLine() {
        this.state.lines.push(Object.fromEntries(this.state.review.line_columns.map((column) => [column.name, false])));
    }

    removeLine(index) {
        this.state.lines.splice(index, 1);
    }

    async confirm() {
        const action = await this.call("action_confirm", [this.state.values], { lines: this.state.lines });
        if (action) {
            this.notification.add(_t("The record was created from the values you checked."), { type: "success" });
            await this.action.doAction(action, { clearBreadcrumbs: true });
        }
    }

    discard() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Discard this document"),
            body: _t("No record will be created from it."),
            confirmLabel: _t("Discard"),
            confirm: async () => {
                if ((await this.call("action_discard")) !== null) {
                    await this.action.doAction("ai_kit_community.ai_kit_extraction_action", { clearBreadcrumbs: true });
                }
            },
            cancel: () => {},
        });
    }

    openRecord() {
        const { res_model, res_id } = this.state.review.record;
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model,
            res_id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add(REVIEW_TAG, ExtractionReview);
