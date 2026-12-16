import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { formatMonetary } from "@web/views/fields/formatters";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/**
 * Follow-up > Collections Dashboard: key figures, overdue by age,
 * top debtors and the credit controllers' workload; every figure opens
 * its list (account.collections.dashboard gives the data and actions).
 */
export class CollectionsDashboard extends Component {
    static template = "base_accounting_kit.CollectionsDashboard";
    static components = { ControlPanel };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = proxy({ data: null, loading: false });
        this.groups = [
            { key: "risk", title: _t("Receivables at Risk"), cards: ["overdue", "overdue_rate", "dso", "disputed"] },
            { key: "activity", title: _t("Collection Activity"), cards: ["promises_week", "broken", "collected", "sent"] },
        ];
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("account.collections.dashboard", "get_dashboard", []);
        this.state.loading = false;
    }

    money(value) {
        return formatMonetary(value || 0, { currencyId: this.state.data.currency_id });
    }

    figure(card) {
        if (card.kind === "money") {
            return this.money(card.value);
        }
        if (card.kind === "percent") {
            return `${Math.round(card.value)} %`;
        }
        if (card.kind === "days") {
            return card.value === null ? "—" : `${Math.round(card.value)}`;
        }
        return `${card.value}`;
    }

    cardsOf(group) {
        return this.state.data.cards.filter((card) => group.cards.includes(card.key));
    }

    icon(card) {
        return {
            overdue: "error",
            overdue_rate: "pie_chart",
            dso: "schedule",
            disputed: "flag",
            promises_week: "event_upcoming",
            broken: "link_off",
            collected: "payments",
            sent: "send",
        }[card.key] || "circle";
    }

    tone(card) {
        return {
            overdue: "danger",
            overdue_rate: "warning",
            dso: "info",
            disputed: "warning",
            promises_week: "info",
            broken: "danger",
            collected: "success",
            sent: "primary",
        }[card.key] || "primary";
    }

    isEmpty(card) {
        return !card.value;
    }

    agingTotal() {
        return this.state.data.aging.reduce((total, bucket) => total + bucket.amount, 0);
    }

    agingShare(bucket) {
        const total = this.state.data.aging.reduce((sum, b) => sum + Math.abs(b.amount), 0);
        return total ? Math.round((Math.abs(bucket.amount) * 100) / total) : 0;
    }

    debtorWidth(debtor) {
        const max = Math.max(...this.state.data.debtors.map((d) => d.amount), 1);
        return `${Math.round((debtor.amount * 100) / max)}%`;
    }

    daysClass(days) {
        if (days > 60) {
            return "text-bg-danger";
        }
        if (days > 30) {
            return "o_kit_collect_badge_late";
        }
        return "text-bg-warning";
    }

    initials(name) {
        return (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
    }

    agingWidth(bucket) {
        const max = Math.max(...this.state.data.aging.map((b) => Math.abs(b.amount)), 1);
        return `${Math.round((Math.abs(bucket.amount) * 100) / max)}%`;
    }

    async open(key, value = null) {
        const action = await this.orm.call("account.collections.dashboard", "action_open", [key, value]);
        await this.actionService.doAction(action);
    }
}

registry.category("actions").add("kit_collections_dashboard", CollectionsDashboard);
