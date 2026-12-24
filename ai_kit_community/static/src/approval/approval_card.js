import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const NUMBER_TYPES = ["integer", "float", "monetary"];
const INPUT_TYPES = {
    integer: "number",
    float: "number",
    monetary: "number",
    date: "date",
    datetime: "datetime-local",
};

/**
 * One action the assistant wants to carry out: what will change, and the
 * buttons to approve, adjust, reject or undo it.
 */
export class ApprovalCard extends Component {
    static template = "ai_kit_community.ApprovalCard";

    props = useProps({
        call: t.object(),
        isBusy: t.boolean().optional(false),
        onApprove: t.function(),
        onReject: t.function(),
        onUndo: t.function(),
    });

    emptyLabel = _t("(empty)");

    setup() {
        this.state = proxy({ isEditing: false, values: {} });
    }

    rows() {
        return this.props.call.preview?.rows || [];
    }

    records() {
        return this.props.call.preview?.records || [];
    }

    hasEditableRows() {
        return this.rows().some((row) => row.editable);
    }

    rowId(row) {
        return `${row.target}:${row.key}`;
    }

    inputType(row) {
        return INPUT_TYPES[row.type] || "text";
    }

    editedValue(row) {
        const value = this.state.values[this.rowId(row)];
        if (value !== undefined) {
            return value;
        }
        if (row.type === "datetime" && row.value) {
            return String(row.value).replace(" ", "T");
        }
        return row.value === false || row.value === null ? "" : row.value;
    }

    startEditing() {
        this.state.values = {};
        this.state.isEditing = true;
    }

    onEdit(row, ev) {
        const target = ev.target;
        let value = target.type === "checkbox" ? target.checked : target.value;
        if (NUMBER_TYPES.includes(row.type) && value !== "") {
            value = Number(value);
        }
        this.state.values[this.rowId(row)] = value;
    }

    approve() {
        const edits = this.rows()
            .filter((row) => this.state.values[this.rowId(row)] !== undefined)
            .map((row) => ({ target: row.target, key: row.key, value: this.state.values[this.rowId(row)] }));
        this.state.isEditing = false;
        this.props.onApprove(edits);
    }
}
