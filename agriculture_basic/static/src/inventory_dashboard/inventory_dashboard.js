import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { AgricultureDashboard } from "../dashboard/dashboard";

export class InventoryDashboard extends AgricultureDashboard {
    static template = "agriculture_basic.InventoryDashboard";
    static model = "agriculture.inventory.dashboard";

    getDefaultFilters() {
        return { farm_id: false };
    }

    onChangeFarm(ev) {
        return this.load({ farm_id: parseInt(ev.target.value) || false });
    }

    /** Bars by value for managers, by number of products for the others: quantities have different units. */
    rows(lines) {
        return lines.map((line) => ({
            key: line.key,
            label: line.label,
            value: this.data.show_value ? line.value : line.count,
            text: this.data.show_value
                ? _t("%(value)s (products: %(count)s)", { value: this.money(line.value), count: line.count })
                : _t("Products: %s", line.count),
        }));
    }
}

registry.category("actions").add("agriculture_basic.inventory_dashboard", InventoryDashboard);
