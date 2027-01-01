import { StudioIcon } from "../icon/studio_icon";
import { findAll } from "../utils/arch";
import { CanvasBase } from "./canvas_base";

export class KanbanCanvas extends CanvasBase {
    static template = "studio_community.KanbanCanvas";
    static components = { StudioIcon };

    /** The template of a card, where the displayed fields live. */
    getCard() {
        return (
            findAll(this.getTree(), (node) => node.tag === "t" && node.attrs["t-name"] === "card")[0] || null
        );
    }

    getCardFields() {
        const card = this.getCard();
        return card ? findAll(card, (node) => node.tag === "field" && this.isVisible(node)) : [];
    }

    getColumnTitles() {
        const groupBy = this.getTree().attrs.default_group_by;
        const selection = this.props.editor.getFields()[groupBy]?.selection;
        if (selection?.length) {
            return selection.slice(0, 3).map((option) => option[1]);
        }
        return ["", "", ""];
    }
}
