import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { useSpecialData } from "@web/views/fields/relational_utils";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Lets an administrator pick a button of the chosen document type by the label
 * that people see on the screen.
 */
export class ApprovalButtonPicker extends Component {
    static template = "approval_management_community.ApprovalButtonPicker";
    static components = { SelectMenu };
    props = useProps({
        ...standardFieldProps,
        placeholder: t.string().optional(),
        required: t.boolean().optional(),
    });

    setup() {
        this.buttons = useSpecialData((orm, props) => {
            const documentType = props.record.data.model_id;
            return orm.call("approval.management.flow", "get_button_options", [
                documentType ? documentType.id : false,
            ]);
        });
    }

    get choices() {
        return this.buttons.data.map(([value, label]) => ({ value, label }));
    }

    get value() {
        return this.props.record.data[this.props.name];
    }

    get label() {
        const choice = this.choices.find((choice) => choice.value === this.value);
        return choice ? choice.label : this.props.record.data.button_label || "";
    }

    onSelect(value) {
        this.props.record.update({ [this.props.name]: value || false });
    }
}

export const approvalButtonPicker = {
    component: ApprovalButtonPicker,
    displayName: _t("Button of a document"),
    supportedTypes: ["char"],
    fieldDependencies: [
        { name: "model_id", type: "many2one", relation: "ir.model" },
        { name: "button_label", type: "char" },
    ],
    extractProps: ({ placeholder }, dynamicInfo) => ({
        placeholder,
        required: dynamicInfo.required,
    }),
};

registry.category("fields").add("approval_button", approvalButtonPicker);
