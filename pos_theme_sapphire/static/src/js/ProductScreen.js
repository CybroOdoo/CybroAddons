import
{ ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { CashierName } from "@point_of_sale/app/components/navbar/cashier_name/cashier_name";
import { patch } from "@web/core/utils/patch";

ProductScreen.components = { ...ProductScreen.components, CashierName };

patch(CashierName.prototype, {
    get sapphireCashierName() {
        return this.pos.accessRight.cashier?.name || "";
    },
});
