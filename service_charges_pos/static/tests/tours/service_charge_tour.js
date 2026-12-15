import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as NumberPopup from "@point_of_sale/../tests/generic_helpers/number_popup_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import { registry } from "@web/core/registry";

/** Click the Service Charge button and confirm the given value. */
const applyCharge = (value) =>
    [
        {
            content: "click the Service Charge button",
            trigger: '.product-screen button:contains("Service Charge")',
            run: "click",
        },
        NumberPopup.enterValue(value),
        Dialog.confirm(),
    ].flat();

registry.category("web_tour.tours").add("service_charge_percentage_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Charge Test Item", "1", "100"),
            applyCharge("10"),
            ProductScreen.totalAmountIs("110.00"),
            // A new charge replaces the previous one
            applyCharge("5"),
            ProductScreen.totalAmountIs("105.00"),
            // A percentage is capped at 100
            applyCharge("150"),
            ProductScreen.totalAmountIs("200.00"),
        ].flat(),
});

registry.category("web_tour.tours").add("service_charge_amount_tour", {
    steps: () =>
        [
            Chrome.startPoS(),
            Dialog.confirm("Open Register"),
            ProductScreen.addOrderline("Charge Test Item", "1", "100"),
            // A fixed amount is not capped at 100
            applyCharge("250"),
            ProductScreen.totalAmountIs("350.00"),
        ].flat(),
});
