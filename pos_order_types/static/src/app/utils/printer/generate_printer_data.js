import { patch } from "@web/core/utils/patch";
import { GeneratePrinterData } from "@point_of_sale/app/utils/printer/generate_printer_data";

patch(GeneratePrinterData.prototype, {
    /**
     * Mirror of the Python override in receipt/pos_order_receipt.py.
     *
     * The POS prints offline, so it rebuilds the receipt payload in JS
     * rather than asking the server. Both must add the same key.
     */
    generateReceiptData() {
        const data = super.generateReceiptData(...arguments);
        if (this.order?.order_type_id?.name) {
            data.extra_data.order_type_name = this.order.order_type_id.name;
        }
        return data;
    },
});
