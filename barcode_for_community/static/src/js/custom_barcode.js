/** @odoo-module */
import { registry } from "@web/core/registry";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { useService, useBus } from "@web/core/utils/hooks";
import { BarcodeDialog } from "./barcode_dialog";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";

const actionRegistry = registry.category("actions");

export class CustomBarcode extends Component {
    static template = "barcode_for_community.Barcode";

    setup() {
        const barcode = useService("barcode");
        this.actionService = useService("action");
        this.sound = useService("barcodeSound");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.orm = useService("orm");
        this.ui = useService("ui");
        this.state = proxy({
            types: [],
            index: 4,
            showOperationModal: false,
        });

        useBus(barcode.bus, "barcode_scanned", (ev) => this.ReadBarcode(ev.detail.barcode));
        onWillStart(async () => {
            await this.getOperationTypes();
        });
    }

    /**
     * Function for all operations types in the corresponding company
     */
    async getOperationTypes() {
        const StockOperation = await this.orm.searchRead(
            "stock.picking.type",
            [
                ["company_id", "=", user.activeCompany.id],
                ["code", "!=", "mrp_operation"],
            ],
            ["name"]
        );
        // One grouped query instead of three counts per operation type
        const groups = await this.orm.formattedReadGroup(
            "stock.picking",
            [
                ["picking_type_id", "in", StockOperation.map((operation) => operation.id)],
                ["state", "in", ["draft", "assigned", "done"]],
            ],
            ["picking_type_id", "state"],
            ["__count"]
        );
        const counts = {};
        for (const group of groups) {
            counts[`${group.picking_type_id[0]}_${group.state}`] = group.__count;
        }
        const operationData = StockOperation.map((operation) => ({
            id: operation.id,
            name: operation.name,
            PickingDraft: counts[`${operation.id}_draft`] || 0,
            PickingReady: counts[`${operation.id}_assigned`] || 0,
            PickingDone: counts[`${operation.id}_done`] || 0,
        }));
        this.state.types = operationData;
    }

    /**
     * Function works when the barcode catches the barcode code and passing the code to python
     */
    async ReadBarcode(barcode) {
        barcode = String(barcode);
        const StockPicking = await this.orm.searchRead(
            "stock.picking",
            [["name", "=", barcode]],
            ["name", "id"]
        );
        const PickingBatch = await this.orm.searchRead(
            "stock.picking.batch",
            [["name", "=", barcode]],
            ["name", "id"]
        );
        if (PickingBatch.length > 0) {
            const { id, name } = PickingBatch[0];
            localStorage.setItem("custom-barcode-batch-transfer", id);
            this.actionService.doAction({
                type: "ir.actions.client",
                name: name,
                tag: "custom_batch_lines_client_action",
                target: "current",
                params: {
                    id,
                },
            });
        } else if (StockPicking.length > 0) {
            const { id, name } = StockPicking[0];
            localStorage.setItem("custom-barcode-inventory", id);
            localStorage.setItem("custom-barcode-inventory-type", "stock-picking");
            this.actionService.doAction({
                type: "ir.actions.client",
                name: name,
                tag: "custom_location_client_action",
                target: "current",
                params: {
                    id,
                },
            });
        } else if (barcode === "action_scrap") {
            this.actionService.doAction({
                name: "Scrap",
                type: "ir.actions.act_window",
                res_model: "stock.scrap",
                views: [[false, "form"]],
                view_mode: "form",
                target: "self",
            });
        } else {
            const data = await rpc("/barcode/main-barcode", {
                code: barcode,
                company_id: user.activeCompany.id,
            });
            if (data.type === "product") {
                this.actionService.doAction({
                    type: "ir.actions.act_window",
                    res_model: "stock.quant",
                    domain: [
                        ["product_id", "=", data.id],
                        ["location_id.usage", "in", ["internal", "transit"]],
                    ],
                    view_mode: "list",
                    name: data.name,
                    views: [[data.stock_list_view_id || false, "list"]],
                    target: "current",
                });
            } else if (data.type === "operation_type" || data.type === "location") {
                localStorage.setItem("custom-barcode-inventory", data.stock_transfer_id);
                localStorage.setItem("custom-barcode-inventory-type", data.type);
                this.actionService.doAction({
                    type: "ir.actions.client",
                    name: data.stock_transfer_name,
                    tag: "custom_location_client_action",
                    target: "current",
                    params: {
                        id: data.stock_transfer_id,
                    },
                });
            } else {
                this.sound.Alert.play();
                this.notification.add("Please scan the product or location or document", {
                    type: "warning",
                    sticky: false,
                });
            }
        }
    }

    /**
     * Function for opening the view for the corresponding operation types
     */
    _onClickOperation(operation_id, name) {
        localStorage.setItem("custom-barcode-operation-type", operation_id);
        localStorage.setItem("custom-barcode-operation-name", name);
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "stock.picking",
            domain: [
                ["picking_type_id", "=", Number(operation_id)],
                "|",
                ["state", "=", "assigned"],
                "&",
                ["state", "=", "draft"],
                ["with_barcode", "=", true],
                "|",
                ["user_id", "=", user.userId],
                ["user_id", "=", false],
            ],
            view_mode: "kanban",
            name: name,
            views: [[false, "kanban"]],
            target: "main",
            // Same as the stored action barcode_for_community.action_barcode_picking_kanban:
            // the path lets the action service reload it (with active_id) from the URL.
            path: "barcode-community-transfers",
            context: {
                active_id: Number(operation_id),
                kanban_view_ref: "barcode_for_community.view_stock_picking_kanban",
            },
        });
    }

    /**
     * Function for opening batch view
     */
    _onClickOpenBatch() {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "stock.picking.batch",
            domain: [
                ["state", "=", "in_progress"],
                "|",
                ["user_id", "=", user.userId],
                ["user_id", "=", false],
            ],
            view_mode: "kanban",
            name: "Batch Transfers",
            views: [[false, "kanban"]],
            target: "main",
            // Same as the stored action barcode_for_community.action_barcode_batch_kanban.
            path: "barcode-community-batches",
            context: {
                kanban_view_ref: "barcode_for_community.view_stock_picking_batch_kanban",
            },
        });
    }

    /**
     * Function for opening product quantity view
     */
    _onClickOpenInventoryAdjustment() {
        this.actionService.doAction({
            type: "ir.actions.client",
            name: "Inventory Adjustment",
            tag: "custom_adjustment_client_action",
            target: "current",
        });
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

    get availableOperations() {
        return this.state.types.slice(0, this.state.index);
    }

    get hasShowMore() {
        const showMore = this.state.types.length;
        return showMore > 4 && this.state.index < showMore;
    }

    handleShowMore() {
        if (this.isSmall) {
            const maxIndex = this.state.types.length;
            this.state.index = Math.min(this.state.index + 6, maxIndex);
        } else {
            this.state.showOperationModal = true;
        }
    }

    get isSmall() {
        return this.ui?.isSmall ?? false;
    }
}

actionRegistry.add("custom_barcode_tags", CustomBarcode);
