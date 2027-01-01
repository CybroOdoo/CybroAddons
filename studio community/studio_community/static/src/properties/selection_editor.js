import { Component, proxy, t, useProps } from "@odoo/owl";
import { StudioIcon } from "../icon/studio_icon";

function slugify(label) {
    return (
        label
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")
            .replace(/^_+|_+$/g, "") || "option"
    );
}

/**
 * Edits the options of a selection field. The stored value of an existing
 * option never changes: records keep pointing to it when it is relabelled.
 */
export class SelectionEditor extends Component {
    static template = "studio_community.SelectionEditor";
    static components = { StudioIcon };
    props = useProps({
        options: t.array(),
        onChange: t.function(),
    });

    setup() {
        this.state = proxy({
            rows: this.props.options.map(([value, label]) => ({ value, label, isNew: false })),
            draft: "",
        });
    }

    notify() {
        this.props.onChange(this.state.rows.map((row) => [row.value, row.label]));
    }

    add() {
        const label = this.state.draft.trim();
        if (!label) {
            return;
        }
        const values = new Set(this.state.rows.map((row) => row.value));
        const base = slugify(label);
        let value = base;
        for (let index = 2; values.has(value); index++) {
            value = `${base}_${index}`;
        }
        this.state.rows.push({ value, label, isNew: true });
        this.state.draft = "";
        this.notify();
    }

    onDraftKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.add();
        }
    }

    rename(row, label) {
        row.label = label;
        this.notify();
    }

    remove(index) {
        this.state.rows.splice(index, 1);
        this.notify();
    }

    move(index, offset) {
        const rows = this.state.rows;
        const target = index + offset;
        if (target < 0 || target >= rows.length) {
            return;
        }
        [rows[index], rows[target]] = [rows[target], rows[index]];
        this.notify();
    }
}
