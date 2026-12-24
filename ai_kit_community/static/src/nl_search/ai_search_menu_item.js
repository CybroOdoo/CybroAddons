import { Component } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { AiSearchDialog } from "./ai_search_dialog";

const SEARCHABLE_VIEWS = ["list", "kanban", "pivot", "graph", "calendar", "activity"];

export class AiSearchMenuItem extends Component {
    static template = "ai_kit_community.AiSearchMenuItem";
    static components = { DropdownItem };

    setup() {
        this.dialog = useService("dialog");
    }

    openDialog() {
        const searchModel = this.env.searchModel;
        this.dialog.add(AiSearchDialog, { resModel: searchModel.resModel, searchModel });
    }
}

registry.category("cogMenu").add(
    "ai_kit_community.search",
    {
        Component: AiSearchMenuItem,
        groupNumber: 5,
        isDisplayed: (env) =>
            Boolean(session.ai_kit_community_enabled) &&
            Boolean(env.searchModel?.resModel) &&
            SEARCHABLE_VIEWS.includes(env.config.viewType),
    },
    { sequence: 5 }
);
