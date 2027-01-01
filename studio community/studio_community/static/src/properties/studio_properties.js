import { Component, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { StudioIcon } from "../icon/studio_icon";
import { getNodeLabel, isTruthy } from "../utils/arch";
import { getFieldIcon, VIEW_TYPES } from "../utils/field_types";
import { ConditionEditor } from "./condition_editor";
import { GroupsPicker } from "./groups_picker";
import { ELEMENT_NAMES, getElementSchema, getViewSchema } from "./schemas";
import { SelectionEditor } from "./selection_editor";

const FIELD_MANAGER = "studio.field.manager";
const FALSY = ["", "0", "False", "false"];

/** Right panel: the properties of the selected element, or of the view. */
export class StudioProperties extends Component {
    static template = "studio_community.StudioProperties";
    static components = { ConditionEditor, GroupsPicker, SelectionEditor, StudioIcon };
    props = useProps({ editor: t.any() });

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.state = proxy({
            /** `{ path, attr }` being turned into a condition, before it has one */
            pendingCondition: null,
            /** `{ field, options }` edited but not saved yet */
            selectionDraft: null,
        });
    }

    // -------------------------------------------------------------------------
    // What is edited
    // -------------------------------------------------------------------------

    getEditor() {
        return this.props.editor;
    }

    getNode() {
        return this.props.editor.getSelectedNode() || this.props.editor.state.tree;
    }

    isView() {
        return this.getNode().path === this.props.editor.state.tree.path;
    }

    getField() {
        const node = this.getNode();
        return node.tag === "field" ? this.props.editor.getFields()[node.attrs.name] || null : null;
    }

    getTitle() {
        const editor = this.props.editor;
        if (this.isView()) {
            const view = VIEW_TYPES.find((candidate) => candidate.type === editor.state.viewType);
            return _t("%s view", view.label);
        }
        return getNodeLabel(this.getNode(), editor.getFields());
    }

    getKind() {
        return this.isView() ? _t("View") : ELEMENT_NAMES[this.getNode().tag] || this.getNode().tag;
    }

    getIcon() {
        if (this.isView()) {
            return VIEW_TYPES.find((view) => view.type === this.props.editor.state.viewType).icon;
        }
        return this.getField() ? getFieldIcon(this.getField().type) : "columns";
    }

    getSchema() {
        const editor = this.props.editor;
        if (this.isView()) {
            return getViewSchema(editor.state.viewType);
        }
        const node = this.getNode();
        return getElementSchema(editor.state.viewType, node, this.getField(), editor.isGroupBy(node));
    }

    // -------------------------------------------------------------------------
    // Attributes
    // -------------------------------------------------------------------------

    getValue(descriptor) {
        return this.getNode().attrs[descriptor.attr] || "";
    }

    /**
     * @param {Object} descriptor
     * @param {string} value
     * @param {HTMLElement} [control] the input the value comes from: it is
     *  put back to the stored value when the server rejects the change
     */
    async setValue(descriptor, value, control) {
        const newValue = (value || "").trim();
        if (newValue === this.getValue(descriptor)) {
            return;
        }
        try {
            await this.props.editor.setAttrs(this.getNode().path, { [descriptor.attr]: newValue || null });
        } catch (error) {
            if (control?.isConnected) {
                control.value = this.getValue(descriptor);
            }
            throw error;
        }
    }

    isChecked(descriptor) {
        const value = this.getNode().attrs[descriptor.attr];
        if (descriptor.on === null) {
            return value === undefined || !FALSY.includes(value);
        }
        return value !== undefined && !FALSY.includes(value);
    }

    toggle(descriptor, checked) {
        const value = checked ? descriptor.on : descriptor.off;
        this.props.editor.setAttrs(this.getNode().path, {
            [descriptor.attr]: value === null ? null : String(value),
        });
    }

    getFieldOptions(descriptor) {
        return Object.values(this.props.editor.getFields())
            .filter(
                (field) =>
                    (!descriptor.fieldTypes || descriptor.fieldTypes.includes(field.type)) &&
                    (!descriptor.groupable || field.groupable)
            )
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    getConditionMode(descriptor) {
        const value = this.getValue(descriptor);
        if (this.isPending(descriptor)) {
            return "conditional";
        }
        if (FALSY.includes(value)) {
            return "never";
        }
        return isTruthy(value) ? "always" : "conditional";
    }

    /** Pending choices belong to one element: they lapse when another is selected. */
    isPending(descriptor) {
        const pending = this.state.pendingCondition;
        return pending?.path === this.getNode().path && pending.attr === descriptor.attr;
    }

    setConditionMode(descriptor, mode) {
        this.state.pendingCondition = null;
        if (mode === "conditional") {
            this.state.pendingCondition = { path: this.getNode().path, attr: descriptor.attr };
            return;
        }
        this.setValue(descriptor, mode === "always" ? "1" : "");
    }

    getConditionValue(descriptor) {
        const value = this.getValue(descriptor);
        return FALSY.includes(value) || isTruthy(value) ? "" : value;
    }

    setCondition(descriptor, expression) {
        this.state.pendingCondition = null;
        this.setValue(descriptor, expression);
    }

    // -------------------------------------------------------------------------
    // Field definition
    // -------------------------------------------------------------------------

    /**
     * A custom field is renamed everywhere; a standard one only in this view,
     * as its definition belongs to an app.
     */
    async setLabel(label) {
        const editor = this.props.editor;
        const node = this.getNode();
        const field = this.getField();
        const newLabel = label.trim();
        if (!newLabel || newLabel === this.getTitle()) {
            return;
        }
        if (field?.manual) {
            await this.orm.call(FIELD_MANAGER, "update_field", [
                editor.props.target.model,
                field.name,
                { label: newLabel },
            ]);
            if (node.attrs.string) {
                await editor.setAttrs(node.path, { string: null });
            } else {
                await editor.refresh();
            }
        } else {
            await editor.setAttrs(node.path, { string: newLabel });
        }
    }

    async setHelp(help) {
        const editor = this.props.editor;
        const field = this.getField();
        if ((help || "") === (field.help || "")) {
            return;
        }
        await this.orm.call(FIELD_MANAGER, "update_field", [editor.props.target.model, field.name, { help }]);
        await editor.refresh();
    }

    canEditOptions() {
        const field = this.getField();
        return Boolean(field?.manual && field.type === "selection" && field.selection);
    }

    getSelectionDraft() {
        const draft = this.state.selectionDraft;
        return draft?.field === this.getField()?.name ? draft.options : null;
    }

    setSelectionDraft(options) {
        this.state.selectionDraft = { field: this.getField().name, options };
    }

    async saveOptions() {
        const editor = this.props.editor;
        const options = this.getSelectionDraft();
        this.state.selectionDraft = null;
        await this.orm.call(FIELD_MANAGER, "update_field", [
            editor.props.target.model,
            this.getField().name,
            { selection: options },
        ]);
        await editor.refresh();
    }

    removeFromView() {
        this.props.editor.removeNode(this.getNode().path);
    }

    deleteField() {
        const editor = this.props.editor;
        const field = this.getField();
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete the field %s?", field.string),
            body: _t("The field is removed from every view and the values stored in it are lost for good."),
            confirmLabel: _t("Delete field"),
            confirmClass: "btn-danger",
            confirm: async () => {
                editor.select(null);
                await this.orm.call(FIELD_MANAGER, "delete_field", [editor.props.target.model, field.name]);
                await editor.refresh();
            },
            cancel: () => {},
        });
    }
}
