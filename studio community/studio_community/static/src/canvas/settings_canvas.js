import { _t } from "@web/core/l10n/translation";
import { StudioIcon } from "../icon/studio_icon";
import { CanvasBase } from "./canvas_base";

const BAR_HEIGHTS = [55, 80, 40, 95, 65, 75];
const TYPE_LABELS = { row: _t("Row"), col: _t("Column"), measure: _t("Measure") };

/** Calendar, pivot and graph views: a sketch and the fields they use. */
export class SettingsCanvas extends CanvasBase {
    static template = "studio_community.SettingsCanvas";
    static components = { StudioIcon };

    setup() {
        this.barHeights = BAR_HEIGHTS;
        this.days = [...Array(28).keys()];
    }

    getViewType() {
        return this.props.editor.state.viewType;
    }

    getViewFields() {
        return this.getTree().children.filter((node) => node.tag === "field" && this.isVisible(node));
    }

    getTypeLabel(node) {
        return TYPE_LABELS[node.attrs.type] || "";
    }
}
