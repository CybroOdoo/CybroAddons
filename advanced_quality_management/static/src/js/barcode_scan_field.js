import { registry } from "@web/core/registry";
import { CharField, charField } from "@web/views/fields/char/char_field";
import { scanBarcode } from "@web/core/barcode/barcode_dialog";
import { useService } from "@web/core/utils/hooks";

export class BarcodeScanCharField extends CharField {
    static template = "advanced_quality_management.BarcodeScanCharField";

    setup() {
        super.setup();
        this.notification = useService("notification");
    }

    async onScanClick() {
        try {
            const barcode = await scanBarcode(this.env);
            if (barcode) {
                await this.props.record.update({ [this.props.name]: barcode });
                // Auto-trigger submission when scanning succeeds
                const primaryButton = document.querySelector('.modal-footer .btn-primary');
                if (primaryButton) {
                    primaryButton.click();
                }
            }
        } catch (err) {
            this.notification.add(err.message || "Failed to scan barcode.", { type: "danger" });
        }
    }
}

registry.category("fields").add("barcode_scan_char", {
    ...charField,
    component: BarcodeScanCharField,
});
