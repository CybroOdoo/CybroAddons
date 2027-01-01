import { StudioIcon } from "../icon/studio_icon";
import { CanvasBase } from "./canvas_base";

const SAMPLE_ROWS = [0, 1, 2, 3];

export class ListCanvas extends CanvasBase {
    static template = "studio_community.ListCanvas";
    static components = { StudioIcon };

    setup() {
        this.rows = SAMPLE_ROWS;
    }

    getColumns() {
        return this.getTree().children.filter(
            (node) => ["field", "button"].includes(node.tag) && this.isVisible(node)
        );
    }

    /** Width of the placeholder bar of a cell, varied to look like data. */
    getBarWidth(column, row) {
        const seed = (column.path.length * 7 + row * 13) % 5;
        return `${45 + seed * 10}%`;
    }

    isNumeric(node) {
        return ["integer", "float", "monetary"].includes(this.getField(node)?.type);
    }
}
