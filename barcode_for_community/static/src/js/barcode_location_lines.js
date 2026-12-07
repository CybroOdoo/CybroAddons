/** @odoo-module */
import { Component, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";

export class CustomBarcodeLocationLines extends Component {
    static template = "barcode_for_community.BarcodeLocationLines";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        transfer: t.object(),
        destination: t.any().optional(),
        type: t.any().optional(),
        notify: t.function(),
        showNotification: t.function(),
    });

    setup() {
        this.actionService = useService("action");
        this.orm = useService("orm");
    }

    get transfer() {
        return this.props.transfer;
    }

    /**
     * Function trigger 'barcode-cancel-stock-move' bus for removing data from the Barcode product view
     */
    _onclickCancel() {
        this.env.bus.trigger("barcode-cancel-stock-move", {
            id: this.transfer.id,
            resModel: this.transfer.res_model,
        });
    }

    /**
     * Function for increment or decrement the quantity of the record by 1
     */
    async _onClickExternalOperation(operation) {
        if (this.transfer.res_model === "stock.move.line") {
            const newQuantity =
                operation === "minus"
                    ? this.transfer.line_quantity - 1
                    : this.transfer.line_quantity + 1;
            await this.orm.write("stock.move.line", [this.transfer.id], {
                quantity: newQuantity,
            });
            this.transfer.line_quantity = newQuantity;
            await this.props.notify();
        } else if (operation === "add") {
            await this.orm.call("barcode.management", "add_move_line_by_one", [this.transfer.id]);
            await this.props.notify();
        } else {
            this.props.showNotification("Quantity cannot be negative");
        }
    }

    handleEditLine() {
        this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                name: "Stock Move Line",
                target: "new",
                res_model: "stock.move.line",
                res_id: this.transfer.id,
                views: [[false, "form"]],
            },
            {
                onClose: async () => await this.props.notify(),
            }
        );
    }
}
