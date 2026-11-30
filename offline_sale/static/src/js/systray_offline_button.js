import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";

/**
 * Systray button component used to open the Offline Sales interface.
 */

class OfflineSystrayButton extends Component {
    static template = "offline_sale.SystrayButton";

    onClick() {
        // Open the offline terminal in a NEW tab so the user doesn't lose their main Odoo session.
        // Because this is triggered by a direct user click, the browser will NOT block it!
        window.open("/offline_sale/ui", "_blank");
    }
}

const systrayItem = {
    Component: OfflineSystrayButton,
};

registry.category("systray").add("offline_sale.systray_button", systrayItem, { sequence: 100 });
