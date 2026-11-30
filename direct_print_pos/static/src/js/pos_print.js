/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { WarningDialog } from "@web/core/errors/error_dialogs";
import { _t } from "@web/core/l10n/translation";
import { ReceiptScreen } from "@point_of_sale/app/screens/receipt_screen/receipt_screen";

patch(ReceiptScreen.prototype, {
    async printReceipt() {
        try {
            const order = this.pos.get_order();
            if (!order) {
                return;
            }
            if (typeof order.id !== "number") {
                this.dialog.add(WarningDialog, {
                    title: _t("Warning:"),
                    message: _t("Order not saved yet. Cannot print unsaved orders."),
                });
                return;
            }
            const response = await rpc("/pos/print_receipt_custom", {
                order_id: order.id,
            });
            if (!response.success) {
                this.dialog.add(WarningDialog, {
                    title: _t("Warning:"),
                    message: _t(response.error),
                });
            }
            if (response.download_url) {
                const a = document.createElement("a");
                a.href = response.download_url;
                a.download = "";
                a.click();
            }
        } catch (err) {
            this.dialog.add(WarningDialog, {
                title: _t("Error:"),
                message: _t("Failed to print the receipt. Please try again."),
            });
        }
    },
});
