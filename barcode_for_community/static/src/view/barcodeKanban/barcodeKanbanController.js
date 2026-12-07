/** @odoo-module */
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { registry } from "@web/core/registry";
import { onMounted, onWillUnmount } from "@odoo/owl";
import { goBackOrDashboard } from "@barcode_for_community/js/navigation";

export class BarcodeKanbanController extends KanbanController {
    static template = "BarcodeKanbanController";

    setup() {
        super.setup();
        onMounted(() => this.env.bus.trigger("TOGGLE_NAVBAR:HIDE", { show: false }));
        onWillUnmount(() => this.env.bus.trigger("TOGGLE_NAVBAR:HIDE", { show: true }));
    }

    handleGoBack() {
        return goBackOrDashboard(this);
    }
}

export const barcodeKanbanView = {
    ...kanbanView,
    Controller: BarcodeKanbanController,
};
registry.category("views").add("barcode_kanban", barcodeKanbanView);
