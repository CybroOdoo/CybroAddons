import { deserializeDate, formatDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { AgricultureDashboard } from "../dashboard/dashboard";

export class FarmOverview extends AgricultureDashboard {
    static template = "agriculture_basic.FarmOverview";
    static model = "agriculture.farm.overview";

    get plotRows() {
        return this.data.land.statuses.map((status) => ({
            key: status.key,
            label: status.label,
            value: status.count,
            text: _t("%(count)s (%(area)s acres)", {
                count: this.integer(status.count),
                area: this.float(status.area),
            }),
        }));
    }

    get cycleRows() {
        return this.data.cycles.statuses.map((status) => ({
            key: status.key,
            label: status.label,
            value: status.count,
            text: this.integer(status.count),
        }));
    }

    get speciesRows() {
        return this.data.livestock.species.map((species) => ({
            key: species.key,
            label: species.label,
            value: species.count,
            text: this.integer(species.count),
        }));
    }

    get profitColor() {
        return this.data.finance.profit < 0 ? "red" : "green";
    }

    date(value) {
        return formatDate(deserializeDate(value));
    }

    dueText(line) {
        if (line.days < 0) {
            return _t("Late by %s d", -line.days);
        }
        return line.days === 0 ? _t("Today") : _t("In %s d", line.days);
    }
}

registry.category("actions").add("agriculture_basic.farm_overview", FarmOverview);
