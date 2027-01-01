import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { SelectionEditor } from "../properties/selection_editor";
import { ModelPicker } from "./model_picker";

const RELATIONAL = ["many2one", "one2many", "many2many"];
const RELATED_TYPES = [
    "char", "text", "html", "integer", "float", "monetary", "boolean", "date", "datetime",
    "selection", "many2one",
];

/** Collects what a field needs beyond a label before it can be created. */
export class FieldDialog extends Component {
    static template = "studio_community.FieldDialog";
    static components = { Dialog, ModelPicker, SelectionEditor };
    props = useProps({
        fieldKind: t.object(),
        model: t.string(),
        fields: t.object(),
        onConfirm: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({
            label: "",
            options: [],
            relation: "",
            relationName: "",
            relatedVia: "",
            relatedFields: {},
            relatedField: "",
        });
    }

    getType() {
        return this.props.fieldKind.type;
    }

    isRelational() {
        return RELATIONAL.includes(this.getType());
    }

    getTitle() {
        return _t("New field: %s", this.props.fieldKind.label);
    }

    selectModel(model) {
        this.state.relation = model.model;
        this.state.relationName = model.name;
        if (!this.state.label) {
            this.state.label = model.name;
        }
    }

    /** Many2one fields of the model: the first hop of a related field. */
    getLinkFields() {
        return Object.values(this.props.fields)
            .filter((field) => field.type === "many2one")
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    async selectLink(name) {
        this.state.relatedVia = name;
        this.state.relatedField = "";
        this.state.relatedFields = {};
        const link = this.props.fields[name];
        if (link) {
            this.state.relatedFields = await this.orm.call(link.relation, "fields_get", [], {
                attributes: ["string", "type"],
            });
        }
    }

    getRelatedOptions() {
        return Object.entries(this.state.relatedFields)
            .filter(([, field]) => RELATED_TYPES.includes(field.type))
            .map(([name, field]) => ({ name, string: field.string }))
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    selectRelated(name) {
        this.state.relatedField = name;
        if (!this.state.label && name) {
            this.state.label = this.state.relatedFields[name].string;
        }
    }

    getError() {
        if (!this.state.label.trim()) {
            return _t("Give the field a label.");
        }
        if (this.getType() === "selection" && !this.state.options.length) {
            return _t("Add at least one option.");
        }
        if (this.isRelational() && !this.state.relation) {
            return _t("Choose the model to link to.");
        }
        if (this.getType() === "related" && !this.state.relatedField) {
            return _t("Choose the field to display.");
        }
        return "";
    }

    confirm() {
        const error = this.getError();
        if (error) {
            this.notification.add(error, { type: "warning" });
            return;
        }
        const values = { label: this.state.label.trim(), type: this.getType() };
        if (values.type === "selection") {
            values.selection = this.state.options;
        } else if (this.isRelational()) {
            values.relation = this.state.relation;
        } else if (values.type === "related") {
            values.type = this.state.relatedFields[this.state.relatedField].type;
            values.related = `${this.state.relatedVia}.${this.state.relatedField}`;
        }
        this.props.close();
        this.props.onConfirm(values);
    }
}
