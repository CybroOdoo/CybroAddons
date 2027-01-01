import { t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { StudioIcon } from "../icon/studio_icon";
import { findAll, getGroupByField } from "../utils/arch";
import { CanvasBase } from "./canvas_base";

export class SearchChip extends CanvasBase {
    static template = "studio_community.SearchChip";
    static components = { StudioIcon };
    props = useProps({ editor: t.any(), node: t.object(), icon: t.string() });
}

export class SearchCanvas extends CanvasBase {
    static template = "studio_community.SearchCanvas";
    static components = { SearchChip, StudioIcon };

    getSearchFields() {
        return this.getTree().children.filter((node) => node.tag === "field" && this.isVisible(node));
    }

    getFilters() {
        return findAll(
            this.getTree(),
            (node) => node.tag === "filter" && !getGroupByField(node) && this.isVisible(node)
        );
    }

    getGroupBys() {
        return findAll(
            this.getTree(),
            (node) => node.tag === "filter" && getGroupByField(node) && this.isVisible(node)
        );
    }

    /** Fields records can be grouped by and that are not offered yet. */
    getGroupableFields() {
        const used = new Set(this.getGroupBys().map((node) => getGroupByField(node)));
        return Object.values(this.props.editor.getFields())
            .filter((field) => field.groupable && !used.has(field.name))
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    addFilter() {
        const filters = this.getFilters();
        const target = filters.length
            ? { path: filters.at(-1).path, position: "after" }
            : { path: this.getTree().path, position: "inside" };
        const name = `studio_filter_${Math.random().toString(36).slice(2, 8)}`;
        this.props.editor.place(
            {
                kind: "component",
                node: { tag: "filter", attrs: { name, string: _t("New filter"), domain: "[]" } },
            },
            target
        );
    }

    addGroupBy(ev) {
        const name = ev.target.value;
        ev.target.value = "";
        const field = this.props.editor.getFields()[name];
        if (!field) {
            return;
        }
        const groupBys = this.getGroupBys();
        const target = groupBys.length
            ? { path: groupBys.at(-1).path, position: "after" }
            : { path: this.getTree().path, position: "inside" };
        this.props.editor.place(
            {
                kind: "component",
                node: {
                    tag: "filter",
                    attrs: {
                        name: `studio_group_by_${name}`,
                        string: field.string,
                        context: `{'group_by': '${name}'}`,
                    },
                },
            },
            target
        );
    }
}
