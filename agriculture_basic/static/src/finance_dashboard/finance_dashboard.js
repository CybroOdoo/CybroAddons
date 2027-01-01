import { registry } from "@web/core/registry";
import { AgricultureDashboard } from "../dashboard/dashboard";

export class FinanceDashboard extends AgricultureDashboard {
    static template = "agriculture_basic.FinanceDashboard";
    static model = "agriculture.finance.dashboard";

    get categoryRows() {
        return this.data.categories.map((category) => ({
            key: category.key,
            label: category.label,
            value: category.amount,
            text: this.money(category.amount),
        }));
    }

    /** Height of a column, on one scale for cost and revenue. */
    height(value) {
        const max = Math.max(...this.data.timeline.flatMap((point) => [point.cost, point.revenue]), 0);
        return max > 0 ? (100 * Math.max(value, 0)) / max : 0;
    }
}

registry.category("actions").add("agriculture_basic.finance_dashboard", FinanceDashboard);
