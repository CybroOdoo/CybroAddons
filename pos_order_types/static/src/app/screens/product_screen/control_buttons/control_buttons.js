import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { SelectionPopup } from "@point_of_sale/app/components/popups/selection_popup/selection_popup";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(ControlButtons.prototype, {
    /**
     * This file handles the functionality of order types in the POS frontend.
     * It manages selection, assignment, and behavior of order types
     * during order creation and processing.
     */
    async onTypeClick() {
        const order = this.pos.getOrder();
        if (!order) {
            return;
        }
        const selectionList = this.pos.config.order_type_ids.map((orderType) => ({
            id: orderType.id,
            label: orderType.name,
            isSelected: orderType.id === order.order_type_id?.id,
            item: orderType,
        }));
        const selectedOrderType = await makeAwaitable(this.dialog, SelectionPopup, {
            title: _t("Select your order type"),
            list: selectionList,
        });
        if (selectedOrderType) {
            order.order_type_id = selectedOrderType;
        }
    },
});
