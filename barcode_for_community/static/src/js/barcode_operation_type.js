/** @odoo-module */
// Import necessary modules and components
import { registry } from "@web/core/registry";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

const actionRegistry = registry.category("actions");

export class CustomBarcodeStockPicking extends Component {
    static template = "barcode_for_community.BarcodeStockPicking";

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({
            stockPicking: [],
        });
        onWillStart(() => this.getStockPicking());
    }

    /**
     * Function for opening the view for the corresponding transfer
     */
    _onClickOpenTransfer(id, name) {
        localStorage.setItem("custom-barcode-inventory", id);
        localStorage.setItem("custom-barcode-inventory-type", "stock-picking");
        this.actionService.doAction({
            type: "ir.actions.client",
            name: name,
            tag: "custom_location_client_action",
            target: "current",
            context: {
                menu: "custom_stock_picking_client_action",
            },
            params: {
                id,
            },
        });
    }

    /**
     * Function for opening the wizard for the corresponding transfer
     */
    OpenStockPicking(ev, id, name) {
        ev.stopPropagation();
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: name,
            res_model: "stock.picking",
            res_id: id,
            target: "current",
            views: [[false, "form"]],
        });
    }

    /**
     * Function for all transfer in the corresponding operation types
     */
    async getStockPicking() {
        this.id = localStorage.getItem("custom-barcode-operation-type");
        this.name = localStorage.getItem("custom-barcode-operation-name");
        this.state.stockPicking = await this.orm.searchRead(
            "stock.picking",
            [
                ["picking_type_id", "=", Number(this.id)],
                "|",
                ["state", "=", "assigned"],
                "&",
                ["state", "=", "draft"],
                ["with_barcode", "=", true],
            ],
            ["name", "state", "partner_id", "scheduled_date"]
        );
    }
}

actionRegistry.add("custom_stock_picking_client_action", CustomBarcodeStockPicking);
