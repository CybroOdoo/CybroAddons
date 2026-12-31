/* global posmodel */

import { registry } from "@web/core/registry";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import * as FloorScreen from "@pos_restaurant/../tests/tours/utils/floor_screen_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as FeedbackScreen from "@point_of_sale/../tests/pos/tours/utils/feedback_screen_util";

registry.category("web_tour.tours").add("pos_order_types_select_order_type", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Letter Tray", "1"),
            // The Order Type button sits next to Pricelist in the Actions popup.
            ProductScreen.clickControlButton("Order Type"),
            {
                content: "Select the 'Delivery' order type",
                trigger: ".selection-item:contains('Delivery')",
                run: "click",
            },
            ProductScreen.clickControlButtonMore(),
            {
                content: "Order Type button now shows the selected value",
                trigger: ".control-buttons .o_order_type_button:contains('Delivery')",
            },
            ProductScreen.clickCloseButton(),
            // Close the order so it is synced to the backend with its type.
            ProductScreen.clickPayButton(),
            PaymentScreen.clickPaymentMethod("Cash"),
            PaymentScreen.clickValidate(),
            FeedbackScreen.isShown(),
            {
                content: "Receipt built by the POS shows the order type",
                trigger: ".pos .feedback-screen",
                async run() {
                    const order = posmodel.getOrder();
                    const data = posmodel.ticketPrinter.getOrderReceiptData(order, {});
                    if (data.extra_data.order_type_name !== "Delivery") {
                        throw new Error(
                            "Receipt payload is missing the order type, got: " +
                                JSON.stringify(data.extra_data.order_type_name)
                        );
                    }
                    const iframe = await posmodel.ticketPrinter.generateIframe(
                        "point_of_sale.pos_order_receipt",
                        data
                    );
                    const doc = iframe.contentDocument || iframe.contentWindow.document;
                    const text = doc.getElementById("pos-receipt").textContent;
                    if (!text.includes("Order Type:") || !text.includes("Delivery")) {
                        throw new Error("Rendered receipt does not display the order type.");
                    }
                },
            },
        ].flat(),
});

// Same check on a restaurant POS, which opens on the floor screen and whose
// pos_restaurant module extends ControlButtons through the same anchor.
registry.category("web_tour.tours").add("pos_order_types_restaurant_order_type", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            FloorScreen.clickNewOrder(),
            ProductScreen.clickControlButton("Order Type"),
            {
                content: "Select the 'Delivery' order type",
                trigger: ".selection-item:contains('Delivery')",
                run: "click",
            },
            ProductScreen.clickControlButtonMore(),
            {
                content: "Order Type button shows the selected value",
                trigger: ".control-buttons .o_order_type_button:contains('Delivery')",
            },
        ].flat(),
});
