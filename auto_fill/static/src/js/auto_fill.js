/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useInputField } from "@web/views/fields/input_field_hook";
import { _t } from "@web/core/l10n/translation";
import { Component, signal, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { rpc } from "@web/core/network/rpc";

export class FieldAutoFill extends Component {
    static template = "FieldAutoFill";
    props = useProps(standardFieldProps);

    input = signal.ref();
    table = signal.ref();

    setup() {
        super.setup();
        this.dialogService = useService("dialog");
        useInputField({
            ref: this.input,
            getValue: () => this.props.record.data[this.props.name] || "",
        });
    }

    /**
     * Keyup handler which displays matching values according to key pressed
     */
    async _onKeyup(ev) {
        const value = ev.target.value;
        const model = this.props.record.resModel;
        const fieldType = this.props.record.fields[this.props.name]?.type;
        const table = this.table();

        if (fieldType === "char") {
            if (!value) {
                if (table) {
                    table.style.display = "none";
                    table.innerHTML = "";
                }
                return;
            }
            const result = await rpc("/matching/records", {
                model: model,
                field: this.props.name,
                value: value,
            });
            if (!table || this.input()?.value !== value) {
                return;
            }
            if (result && result.length > 0) {
                table.style.display = "block";
                table.innerHTML = "";
                for (let i = 0; i < result.length; i++) {
                    const row = table.insertRow();
                    const cell = row.insertCell(0);
                    cell.textContent = result[i][0] !== undefined ? result[i][0] : result[i];
                }
            } else {
                table.style.display = "none";
                table.innerHTML = "";
            }
        } else {
            this.dialogService.add(AlertDialog, {
                body: _t("Only supported for 'char' fields. Please change the field type to 'char'."),
            });
            return false;
        }
    }

    /**
     * Function to add data to the input field from the table when clicked
     */
    _onTableRowClicked(ev) {
        if (ev.target.tagName.toLowerCase() !== "td") {
            return;
        }
        const text = ev.target.textContent;
        const inputEl = this.input();
        if (inputEl) {
            inputEl.value = text;
            inputEl.dispatchEvent(new InputEvent("input", { bubbles: true }));
        }
        this.props.record.update({ [this.props.name]: text });
        const table = this.table();
        if (table) {
            table.style.display = "none";
            table.innerHTML = "";
        }
    }

    /**
     * Close matching dropdown when blurring input
     */
    _onBlur() {
        setTimeout(() => {
            const table = this.table?.();
            if (table) {
                table.style.display = "none";
            }
        }, 200);
    }
}

export const fieldAutoFill = {
    component: FieldAutoFill,
    supportedTypes: ["char"],
};

registry.category("fields").add("auto_fill", fieldAutoFill);
