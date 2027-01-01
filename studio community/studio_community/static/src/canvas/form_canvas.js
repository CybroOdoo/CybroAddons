import { proxy, t, useProps } from "@odoo/owl";
import { StudioIcon } from "../icon/studio_icon";
import { CanvasBase } from "./canvas_base";

const CONTAINER_TAGS = ["sheet", "form"];
const TABLE_TYPES = ["one2many", "many2many"];

/** One node of a form architecture, drawing its children recursively. */
export class FormNode extends CanvasBase {
    static template = "studio_community.FormNode";
    props = useProps({
        editor: t.any(),
        node: t.object(),
        inGroup: t.boolean().optional(false),
    });

    setup() {
        this.state = proxy({ activePage: 0 });
    }

    getNode() {
        return this.props.node;
    }

    isContainer() {
        return CONTAINER_TAGS.includes(this.props.node.tag);
    }

    getContainerClass(node) {
        const dropClass = this.props.editor.getDropClass(node.path);
        return `${node.tag === "sheet" ? "o_studio_community_sheet" : ""} ${dropClass}`;
    }

    hasSubGroups() {
        return this.props.node.children.some((child) => child.tag === "group");
    }

    /** How a field is sketched: the shape tells its type at a glance. */
    getFieldShape() {
        const node = this.props.node;
        const type = this.getField(node)?.type;
        const widget = node.attrs.widget;
        if (widget === "statusbar") {
            return "status";
        }
        if (widget === "priority") {
            return "stars";
        }
        if (widget === "image") {
            return "image";
        }
        if (widget === "many2many_tags") {
            return "tags";
        }
        if (TABLE_TYPES.includes(type)) {
            return "table";
        }
        if (type === "boolean") {
            return "check";
        }
        if (["text", "html"].includes(type)) {
            return "area";
        }
        if (["selection", "many2one", "date", "datetime"].includes(type)) {
            return "select";
        }
        return "line";
    }

    getStatusOptions() {
        return (this.getField(this.props.node)?.selection || []).slice(0, 5);
    }

    showLabel() {
        const node = this.props.node;
        return this.props.inGroup && node.attrs.nolabel !== "1" && node.attrs.widget !== "statusbar";
    }

    getPages() {
        return this.props.node.children.filter((child) => child.tag === "page" && this.isVisible(child));
    }

    getActivePage() {
        const pages = this.getPages();
        return pages[Math.min(this.state.activePage, pages.length - 1)] || null;
    }

    onPageClick(ev, page, index) {
        this.state.activePage = index;
        this.onSelect(ev, page);
    }

    /** Whether a generic element holds something worth drawing. */
    hasContent(node) {
        return (
            ["field", "button", "group", "notebook", "separator", "label", "widget"].includes(node.tag) ||
            node.children.some((child) => this.hasContent(child))
        );
    }
}
// a node draws its children with itself
FormNode.components = { FormNode, StudioIcon };

export class FormCanvas extends CanvasBase {
    static template = "studio_community.FormCanvas";
    static components = { FormNode };
}
