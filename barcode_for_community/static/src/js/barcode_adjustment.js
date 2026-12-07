/** @odoo-module */
// Import necessary modules and components
import { registry } from "@web/core/registry";
import { BarcodeDialog } from "./barcode_dialog";
import { Component, onMounted, onWillUnmount, proxy } from "@odoo/owl";
import { useService, useBus } from "@web/core/utils/hooks";
import { CustomBarcodeAdjustmentLines } from "./barcode_adjustment_lines";
import { rpc } from "@web/core/network/rpc";
import { goBackOrDashboard } from "@barcode_for_community/js/navigation";

export const scrollToView = (selector, args = {}) => {
    const element = document.querySelector(selector);
    if (element) {
        element.scrollIntoView({
            behavior: "smooth",
            block: "start",
            ...args,
        });
    }
    // If the target element is not yet in the DOM, scrolling is skipped silently
};
const actionRegistry = registry.category("actions");

export class CustomBarcodeAdjustment extends Component {
    static template = "barcode_for_community.BarcodeAdjustment";
    static components = { CustomBarcodeAdjustmentLines };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.ui = useService("ui");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        const barcode = useService("barcode");
        this.sound = useService("barcodeSound");
        this.location = false;
        this.state = proxy({
            adjust_stock: [],
            selected_stock: [],
            locationName: "",
        });
        onMounted(() => this.env.bus.trigger("TOGGLE_NAVBAR:HIDE", { show: false }));
        onWillUnmount(() => this.env.bus.trigger("TOGGLE_NAVBAR:HIDE", { show: true }));
        useBus(barcode.bus, "barcode_scanned", (ev) => this.ReadBarcode(ev.detail.barcode));
        useBus(this.env.bus, "barcode-cancel-stock-quantity", (ev) =>
            this._onClickCancelSelected(ev.detail)
        );
        useBus(this.env.bus, "barcode-applying-multi-stock-quantity", (ev) =>
            this.MultiApplyQuantity(ev.detail)
        );
        this.getAdjustmentData();
    }

    /**
     * Function for cancelling the selected records in the view
     */
    async _onClickCancelSelected(ids) {
        ids = [...ids];
        await rpc("/barcode-adjustment/cancel_stock_quant", {
            quant_ids: ids,
        });
        this.state.selected_stock = this.state.selected_stock.filter((id) => !ids.includes(id));
        this.state.adjust_stock = this.state.adjust_stock.filter((item) => !ids.includes(item.id));
    }

    /**
     * Function for applying the selected records in the view
     */
    async _onClickApplySelected() {
        if (this.state.selected_stock.length) {
            const selected = [...this.state.selected_stock];
            const response = await rpc("/barcode-adjustment/apply_multiple_inventory", {
                quant_ids: selected,
            });
            this.actionService.doAction("soft_reload");
            if (response) {
                this.actionService.doAction(response);
            }
            this.state.adjust_stock = this.state.adjust_stock.filter(
                (item) => !selected.includes(item.id)
            );
            this.state.selected_stock = [];
        } else {
            this.sound.Danger.play();
            this.notification.add("Please select minimum one product ", {
                type: "warning",
                sticky: false,
            });
        }
    }

    /**
     * Function change the data from the list that are confirmed
     */
    MultiApplyQuantity(data) {
        if (data.value) {
            this.state.selected_stock.push(data.id);
        } else {
            this.state.selected_stock = this.state.selected_stock.filter((item) => item !== data.id);
        }
    }

    /**
     * Function for open web cam and scan the barcode
     */
    _onClickScanProduct() {
        this.dialog.add(BarcodeDialog, {
            title: "Barcode Scanner",
            ReadBarcode: (result) => {
                this.ReadBarcode(result);
            },
        });
    }

    /**
     * Function works when the barcode catches the barcode code and passing the code to python
     */
    async ReadBarcode(barcode) {
        barcode = String(barcode);
        if (barcode === "action_main_menu") {
            this.actionService.doAction({
                type: "ir.actions.client",
                name: "Barcode",
                tag: "custom_barcode_tags",
                target: "inline",
            });
        } else if (barcode === "action_validate") {
            this._onClickApplySelected();
        } else {
            const response = await rpc("/barcode-adjustment/product-barcode", {
                code: barcode,
                location: this.location,
            });
            if (response.type === "location") {
                this.state.locationName = response.name;
                this.location = response.id;
            } else if (response.type === "not_storable") {
                this.sound.Alert.play();
                this.notification.add(
                    "The product " +
                        response.name +
                        " is not a storable product please scan a storable product",
                    {
                        type: "warning",
                        sticky: false,
                    }
                );
            } else if (response.type === "product") {
                this.state.adjust_stock.unshift(response);
            } else if (response.type === "exist_product") {
                const taskIndex = this.state.adjust_stock.findIndex(
                    (task) => task["id"] === response.id
                );
                if (response.error) {
                    this.notification.add(
                        "The Serial Number " +
                            response.lot_id +
                            " is already used in these location(s): " +
                            response.location_id +
                            "., try again",
                        {
                            type: "warning",
                            sticky: false,
                        }
                    );
                } else if (taskIndex !== -1) {
                    if (taskIndex !== 0) {
                        const task = this.state.adjust_stock.splice(taskIndex, 1)[0];
                        this.state.adjust_stock.unshift(task);
                    }
                    this.state.adjust_stock.find((task) => task["id"] === response.id)
                        .inv_quantity++;
                }
            } else {
                this.sound.Alert.play();
                this.notification.add("Product or Location is not found, try again", {
                    type: "warning",
                    sticky: false,
                });
            }
            setTimeout(() => scrollToView(".dummy-top"), 300);
        }
    }

    /**
     * Function for displaying the data in the inventory adjustment view
     */
    async getAdjustmentData() {
        this.state.adjust_stock = await rpc("/barcode-adjustment/get_adjustment_stock_data", {});
    }

    handleGoBack() {
        return goBackOrDashboard(this);
    }

    get isSmall() {
        return this.ui?.isSmall ?? false;
    }
}

actionRegistry.add("custom_adjustment_client_action", CustomBarcodeAdjustment);
