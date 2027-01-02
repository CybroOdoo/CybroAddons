import { patch } from "@web/core/utils/patch";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";

/** Hide "Export" when an access profile refuses it: the server marks the view. */
const withoutExport = {
    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems(...arguments);
        if (items.export && this.env.config.viewArch?.getAttribute("access_studio_no_export")) {
            items.export = { ...items.export, isAvailable: () => false };
        }
        return items;
    },
};

patch(ListController.prototype, withoutExport);
patch(KanbanController.prototype, { ...withoutExport });
