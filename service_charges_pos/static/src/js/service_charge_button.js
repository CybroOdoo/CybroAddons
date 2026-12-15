/** @odoo-module */

import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { NumberPopup } from "@point_of_sale/app/components/popups/number_popup/number_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(ControlButtons.prototype, {
    async onClickServiceCharge() {
        const payload = await makeAwaitable(this.dialog, NumberPopup, {
            title: _t("Service Charge"),
            startingValue: this.pos.config.service_charge,
        });
        const parsed = parseFloat(payload);
        let value = Math.max(0, Number.isFinite(parsed) ? parsed : 0);
        // A percentage charge cannot exceed 100% of the order total
        if (this.pos.config.service_charge_type === "percentage") {
            value = Math.min(100, value);
        }
        if (value > 0) {
            await this.applyServiceCharge(value);
        }
    },

    async applyServiceCharge(value) {
        const order = this.pos.getOrder();
        const product = this.pos.config.service_product_id;

        if (!product) {
            this.dialog.add(AlertDialog, {
                title: _t("Missing Product"),
                body: _t("Service product is not configured in POS settings."),
            });
            return;
        }
        // Replace any service charge already on the order
        order
            .getOrderlines()
            .filter((line) => line.getProduct() === product)
            .forEach((line) => order.removeOrderline(line));

        const price =
            this.pos.config.service_charge_type === "amount"
                ? value
                : (order.priceIncl * value) / 100;
        await this.pos.addLineToCurrentOrder({
            product_tmpl_id: product.product_tmpl_id,
            price_unit: price,
            taxes_id: [],
        });
    },
});
