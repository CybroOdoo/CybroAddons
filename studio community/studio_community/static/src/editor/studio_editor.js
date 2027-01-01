import { Component, proxy, useListener, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FormCanvas } from "../canvas/form_canvas";
import { KanbanCanvas } from "../canvas/kanban_canvas";
import { ListCanvas } from "../canvas/list_canvas";
import { SearchCanvas } from "../canvas/search_canvas";
import { SettingsCanvas } from "../canvas/settings_canvas";
import { FieldDialog } from "../dialogs/field_dialog";
import { StudioIcon } from "../icon/studio_icon";
import { StudioPalette } from "../palette/studio_palette";
import { StudioProperties } from "../properties/studio_properties";
import { screenProps, StudioTopbar } from "../topbar/studio_topbar";
import {
    findAll,
    findNode,
    getGroupByField,
    getParentPath,
    isAlwaysInvisible,
    parseArch,
} from "../utils/arch";
import { NUMERIC_TYPES, VIEW_TYPES } from "../utils/field_types";

const EDITOR_MODEL = "studio.view.editor";
const CANVAS = {
    form: FormCanvas,
    list: ListCanvas,
    kanban: KanbanCanvas,
    search: SearchCanvas,
    calendar: SettingsCanvas,
    pivot: SettingsCanvas,
    graph: SettingsCanvas,
};

/**
 * The view editor: a palette, a canvas showing the view and a properties
 * panel. Every change is sent to the server as an operation on the node at a
 * given path, and the view is redrawn from the architecture it returns.
 */
export class StudioEditor extends Component {
    static template = "studio_community.StudioEditor";
    static components = { StudioIcon, StudioPalette, StudioProperties, StudioTopbar };
    props = useProps(screenProps);

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.viewTypes = VIEW_TYPES;
        this.state = proxy({
            viewType: this.props.target.viewType || "form",
            viewId: this.props.target.viewId || false,
            data: null,
            tree: null,
            selectedPath: null,
            dropPath: null,
            dropPosition: null,
            device: "desktop",
            showInvisible: false,
            isSaving: false,
            sessionChanges: 0,
        });
        /** Tail of the queue of server calls changing the view. */
        this.pending = Promise.resolve();
        /** What is being dragged; plain data, read on drop. */
        this.dragged = null;
        // the screen is drawn at once and filled when the view arrives
        this.load();
        useListener(window, "keydown", (ev) => this.onKeydown(ev));
    }

    // -------------------------------------------------------------------------
    // Loading
    // -------------------------------------------------------------------------

    async load(viewType = this.state.viewType, viewId = this.state.viewId) {
        const data = await this.orm.call(EDITOR_MODEL, "get_editor_data", [
            this.props.target.model,
            viewType,
            viewId,
        ]);
        this.setData(data);
    }

    setData(data) {
        // the canvas is chosen by the view type: all three change together
        this.state.viewType = data.view_type;
        this.state.data = data;
        this.state.tree = parseArch(data.arch);
        this.state.viewId = data.view_id;
        if (this.state.selectedPath && !findNode(this.state.tree, this.state.selectedPath)) {
            this.state.selectedPath = null;
        }
    }

    async switchView(viewType) {
        const available = this.state.data.available_types.find((view) => view.type === viewType);
        this.state.selectedPath = null;
        if (available.exists) {
            await this.load(viewType, false);
            return;
        }
        const data = await this.orm.call(EDITOR_MODEL, "create_view", [
            this.props.target.model,
            viewType,
            this.props.target.actionId || false,
        ]);
        this.props.markDirty();
        this.setData(data);
    }

    getCanvas() {
        return CANVAS[this.state.viewType];
    }

    // -------------------------------------------------------------------------
    // Selection
    // -------------------------------------------------------------------------

    select(path) {
        this.state.selectedPath = path;
    }

    getSelectedNode() {
        return findNode(this.state.tree, this.state.selectedPath);
    }

    isSelected(path) {
        return this.state.selectedPath === path;
    }

    // -------------------------------------------------------------------------
    // Changes
    // -------------------------------------------------------------------------

    /**
     * Run a server call returning fresh editor data. Calls are queued: a
     * change made while another one is being saved is applied right after it.
     */
    run(method, args = []) {
        const next = this.pending.then(() => this._run(method, args));
        // a failed call must not block the following ones
        this.pending = next.catch(() => {});
        return next;
    }

    async _run(method, args) {
        this.state.isSaving = true;
        try {
            const data = await this.orm.call(EDITOR_MODEL, method, [
                this.props.target.model,
                this.state.viewType,
                this.state.viewId,
                ...args,
            ]);
            this.props.markDirty();
            this.setData(data);
            return true;
        } finally {
            this.state.isSaving = false;
        }
    }

    async apply(operations) {
        const done = await this.run("edit_view", [operations]);
        if (done) {
            this.state.sessionChanges++;
        }
        return done;
    }

    setAttrs(path, attrs) {
        return this.apply([{ op: "set", target: path, attrs }]);
    }

    async removeNode(path) {
        if (path === this.state.tree.path) {
            return;
        }
        this.state.selectedPath = null;
        await this.apply([{ op: "remove", target: path }]);
    }

    undo() {
        return this.run("undo");
    }

    redo() {
        return this.run("redo");
    }

    resetView() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Reset this view?"),
            body: _t("Every change made with Studio on this view will be dropped. Fields you created are kept."),
            confirmLabel: _t("Reset view"),
            confirm: async () => {
                this.state.selectedPath = null;
                await this.run("reset_view");
            },
            cancel: () => {},
        });
    }

    /** Reload after a change made outside the view, e.g. on a field. */
    async refresh() {
        this.props.markDirty();
        await this.load();
    }

    // -------------------------------------------------------------------------
    // Adding elements
    // -------------------------------------------------------------------------

    /**
     * Where an element lands when it is added without being dragged: after
     * the selection, or at the end of the most natural container of the view.
     */
    getDefaultTarget() {
        const selected = this.getSelectedNode();
        const tree = this.state.tree;
        if (selected && selected.path !== tree.path) {
            return ["group", "page", "sheet", "notebook"].includes(selected.tag)
                ? { path: selected.path, position: "inside" }
                : { path: selected.path, position: "after" };
        }
        if (this.state.viewType === "form") {
            // a group the user sees at once: not hidden, and outside the tabs if possible
            const groups = findAll(
                tree,
                (node) =>
                    node.tag === "group" &&
                    !isAlwaysInvisible(node) &&
                    node.children.some((child) => child.tag === "field")
            );
            const container =
                groups.find((group) => !group.path.includes("/notebook")) ||
                groups[0] ||
                findAll(tree, (node) => node.tag === "sheet")[0] ||
                tree;
            return { path: container.path, position: "inside" };
        }
        if (this.state.viewType === "kanban") {
            const card = findAll(tree, (node) => node.tag === "t" && node.attrs["t-name"] === "card")[0];
            return { path: (card || tree).path, position: "inside" };
        }
        if (this.state.viewType === "search") {
            const fields = tree.children.filter((node) => node.tag === "field");
            return fields.length
                ? { path: fields.at(-1).path, position: "after" }
                : { path: tree.path, position: "inside" };
        }
        return { path: tree.path, position: "inside" };
    }

    /** Wrap a field node as the container at `target` requires. */
    wrapFieldNode(node, target, field) {
        const container = findNode(this.state.tree, target.path);
        if (this.state.viewType === "form" && target.position === "inside") {
            if (["sheet", "page", "form"].includes(container?.tag)) {
                return { tag: "group", children: [node] };
            }
        }
        if (["pivot", "graph"].includes(this.state.viewType)) {
            const isMeasure = NUMERIC_TYPES.includes(field.type);
            node.attrs = { ...node.attrs, type: isMeasure ? "measure" : "row" };
        }
        return node;
    }

    /**
     * Where a layout block lands when it is added without being dragged:
     * in the selected tab, or at the end of the sheet. Other views keep the
     * place a field would get.
     */
    getBlockTarget() {
        if (this.state.viewType !== "form") {
            return this.getDefaultTarget();
        }
        const selected = this.getSelectedNode();
        if (selected?.tag === "page") {
            return { path: selected.path, position: "inside" };
        }
        const tree = this.state.tree;
        const sheet = findAll(tree, (node) => node.tag === "sheet")[0] || tree;
        return { path: sheet.path, position: "inside" };
    }

    /**
     * Keep the form valid whatever the block is dropped on.
     *
     * A group or a notebook nested in a group of fields turns that group into
     * columns and its fields lose their labels: such a block goes after the
     * outermost group instead. A tab only lives in a notebook: it is
     * redirected to one, or given one.
     */
    adaptComponent(node, target) {
        if (this.state.viewType === "form" && ["group", "notebook"].includes(node.tag)) {
            let containerPath =
                target.position === "inside" ? target.path : getParentPath(target.path);
            let container = findNode(this.state.tree, containerPath);
            while (container?.tag === "group") {
                target = { path: container.path, position: "after" };
                containerPath = getParentPath(container.path);
                container = findNode(this.state.tree, containerPath);
            }
            return { node, target };
        }
        if (node.tag !== "page") {
            return { node, target };
        }
        const container = findNode(this.state.tree, target.path);
        const isInNotebook =
            (container?.tag === "notebook" && target.position === "inside") ||
            (container?.tag === "page" && target.position !== "inside");
        if (isInNotebook) {
            return { node, target };
        }
        const notebook = findAll(this.state.tree, (candidate) => candidate.tag === "notebook").at(-1);
        if (notebook) {
            return { node, target: { path: notebook.path, position: "inside" } };
        }
        return { node: { tag: "notebook", children: [node] }, target };
    }

    /**
     * Add what the palette offers at `target`.
     *
     * @param {Object} item `{ kind: "new", fieldKind }`, `{ kind: "existing",
     *  name }` or `{ kind: "component", node }`
     * @param {{ path: string, position: string }} [target]
     */
    async place(item, target) {
        const isDefaultTarget = !target;
        target ??= this.getDefaultTarget();
        if (item.kind === "move") {
            await this.apply([{ op: "move", source: item.path, target: target.path, position: target.position }]);
            return;
        }
        if (item.kind === "component") {
            const adapted = this.adaptComponent(item.node, isDefaultTarget ? this.getBlockTarget() : target);
            await this.apply([
                {
                    op: "add",
                    target: adapted.target.path,
                    position: adapted.target.position,
                    node: adapted.node,
                },
            ]);
            return;
        }
        if (item.kind === "existing") {
            const field = this.state.data.fields[item.name];
            const node = this.wrapFieldNode({ tag: "field", attrs: { name: item.name } }, target, field);
            await this.apply([{ op: "add", target: target.path, position: target.position, node }]);
            return;
        }
        const fieldKind = item.fieldKind;
        const create = async (values) => {
            const attrs = fieldKind.widget ? { widget: fieldKind.widget } : {};
            const node = this.wrapFieldNode({ tag: "field", attrs }, target, values);
            await this.apply([
                { op: "add", target: target.path, position: target.position, node, new_field: values },
            ]);
        };
        if (fieldKind.needsSetup) {
            this.dialog.add(FieldDialog, {
                fieldKind,
                model: this.props.target.model,
                fields: this.state.data.fields,
                onConfirm: create,
            });
        } else {
            await create({
                label: this.getDefaultLabel(fieldKind),
                type: fieldKind.type,
                selection: fieldKind.selection,
            });
        }
    }

    /** A label no other field of the model has: "New Text", "New Text 2"… */
    getDefaultLabel(fieldKind) {
        const labels = new Set(Object.values(this.state.data.fields).map((field) => field.string));
        const base = _t("New %s", fieldKind.label);
        let label = base;
        for (let index = 2; labels.has(label); index++) {
            label = `${base} ${index}`;
        }
        return label;
    }

    // -------------------------------------------------------------------------
    // Drag and drop
    // -------------------------------------------------------------------------

    onDragStart(ev, item) {
        this.dragged = item;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", item.kind);
        ev.stopPropagation();
    }

    onDragEnd() {
        this.dragged = null;
        this.state.dropPath = null;
        this.state.dropPosition = null;
    }

    /**
     * @param {DragEvent} ev
     * @param {string} path node hovered
     * @param {"vertical"|"horizontal"|"inside"} mode how the pointer position
     *  translates into before/after, or always inside
     */
    onDragOver(ev, path, mode = "vertical") {
        const item = this.dragged;
        if (!item) {
            return;
        }
        if (item.kind === "move" && (path === item.path || path.startsWith(`${item.path}/`))) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        let position = "inside";
        if (mode !== "inside") {
            const rect = ev.currentTarget.getBoundingClientRect();
            const isFirstHalf =
                mode === "horizontal"
                    ? ev.clientX < rect.left + rect.width / 2
                    : ev.clientY < rect.top + rect.height / 2;
            position = isFirstHalf ? "before" : "after";
        }
        if (this.state.dropPath !== path || this.state.dropPosition !== position) {
            this.state.dropPath = path;
            this.state.dropPosition = position;
        }
    }

    async onDrop(ev) {
        const item = this.dragged;
        const target = { path: this.state.dropPath, position: this.state.dropPosition };
        this.onDragEnd();
        if (!item || !target.path) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        await this.place(item, target);
    }

    /** CSS classes showing where the dragged element would land. */
    getDropClass(path) {
        if (this.state.dropPath !== path) {
            return "";
        }
        return `o_studio_community_drop_${this.state.dropPosition}`;
    }

    // -------------------------------------------------------------------------
    // Keyboard
    // -------------------------------------------------------------------------

    onKeydown(ev) {
        const isTyping = ev.target.closest?.("input, textarea, select, [contenteditable=true], .modal");
        if (isTyping || !this.state.data) {
            return;
        }
        const withControl = ev.ctrlKey || ev.metaKey;
        if (withControl && ev.key.toLowerCase() === "z" && !ev.shiftKey && this.state.data.can_undo) {
            ev.preventDefault();
            this.undo();
        } else if (
            withControl &&
            (ev.key.toLowerCase() === "y" || (ev.key.toLowerCase() === "z" && ev.shiftKey)) &&
            this.state.data.can_redo
        ) {
            ev.preventDefault();
            this.redo();
        } else if (ev.key === "Delete" && this.state.selectedPath) {
            ev.preventDefault();
            this.removeNode(this.state.selectedPath);
        } else if (ev.key === "Escape") {
            this.select(null);
        }
    }

    // -------------------------------------------------------------------------
    // Helpers shared with the canvases
    // -------------------------------------------------------------------------

    getFields() {
        return this.state.data.fields;
    }

    /** Names of the fields the view already displays. */
    getFieldsInView() {
        return new Set(
            findAll(this.state.tree, (node) => node.tag === "field").map((node) => node.attrs.name)
        );
    }

    isGroupBy(node) {
        return node.tag === "filter" && Boolean(getGroupByField(node));
    }
}
