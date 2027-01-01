import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { StudioIcon } from "../icon/studio_icon";
import { FIELD_KINDS, getFieldIcon } from "../utils/field_types";

/** Components each view type accepts besides fields. */
const COMPONENTS = {
    form: [
        {
            key: "group",
            label: _t("Two columns"),
            icon: "columns",
            node: { tag: "group", children: [{ tag: "group" }, { tag: "group" }] },
        },
        {
            key: "notebook",
            label: _t("Tabs"),
            icon: "tabs",
            node: {
                tag: "notebook",
                children: [{ tag: "page", attrs: { string: _t("New tab") }, children: [{ tag: "group" }] }],
            },
        },
        {
            key: "page",
            label: _t("Tab"),
            icon: "form",
            node: { tag: "page", attrs: { string: _t("New tab") }, children: [{ tag: "group" }] },
        },
        { key: "separator", label: _t("Separator"), icon: "minus", node: { tag: "separator", attrs: { string: _t("Section") } } },
    ],
    search: [
        {
            key: "filter",
            label: _t("Filter"),
            icon: "filter",
            node: { tag: "filter", attrs: { string: _t("New filter"), domain: "[]" } },
        },
        { key: "separator", label: _t("Separator"), icon: "minus", node: { tag: "separator" } },
    ],
};

export class StudioPalette extends Component {
    static template = "studio_community.StudioPalette";
    static components = { StudioIcon };
    props = useProps({ editor: t.any() });

    setup() {
        this.fieldKinds = FIELD_KINDS;
        this.state = proxy({ tab: "new", search: "" });
    }

    getComponents() {
        const components = COMPONENTS[this.props.editor.state.viewType] || [];
        return components.map((component) => ({
            ...component,
            // each drop needs its own name: views locate elements by name
            item: { kind: "component", node: this.withUniqueName(component.node) },
        }));
    }

    withUniqueName(node) {
        const suffix = Math.random().toString(36).slice(2, 8);
        return { ...node, attrs: { ...node.attrs, name: `studio_${node.tag}_${suffix}` } };
    }

    getExistingFields() {
        const editor = this.props.editor;
        const inView = editor.getFieldsInView();
        const search = this.state.search.trim().toLowerCase();
        return Object.values(editor.getFields())
            .filter(
                (field) =>
                    !search ||
                    field.string.toLowerCase().includes(search) ||
                    field.name.toLowerCase().includes(search)
            )
            .sort((a, b) => a.string.localeCompare(b.string))
            .map((field) => ({ ...field, icon: getFieldIcon(field.type), inView: inView.has(field.name) }));
    }

    onDragStart(ev, item) {
        this.props.editor.onDragStart(ev, item);
    }

    add(item) {
        this.props.editor.place(item);
    }
}
