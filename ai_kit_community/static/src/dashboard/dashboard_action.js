import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { DashboardChart } from "./dashboard_chart";

const PERIODS = [
    { key: "7", label: _t("7 days") },
    { key: "30", label: _t("30 days") },
    { key: "month", label: _t("This month") },
];
const BAR_COLORS = { ok: "bg-success", warning: "bg-warning", danger: "bg-danger" };
const ISSUE_COLORS = { warning: "text-warning", danger: "text-danger" };
const ISSUE_TONES = { warning: "bg-warning-subtle", danger: "bg-danger-subtle" };
const TONES = {
    primary: "bg-primary-subtle text-primary",
    success: "bg-success-subtle text-success",
    info: "bg-info-subtle text-info",
    warning: "bg-warning-subtle text-warning",
    danger: "bg-danger-subtle text-danger",
};
const ISSUE_ICONS = { warning: "warning", danger: "error" };

/** Landing page of AI Kit: what waits for the user, how AI is used, what needs fixing. */
export class DashboardAction extends Component {
    static template = "ai_kit_community.DashboardAction";
    static components = { DashboardChart };

    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.assistant = useService("ai_kit_community.assistant");
        this.periods = PERIODS;
        this.state = proxy({ data: null, period: "30" });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("ai.kit.dashboard", "get_dashboard", [], {
            period: this.state.period,
        });
    }

    async setPeriod(period) {
        this.state.period = period;
        await this.load();
    }

    /** Open the list behind a figure, or the configuration screen that fixes an issue. */
    openLink(target) {
        if (target.action) {
            return this.action.doAction(target.action);
        }
        const link = target.link || target;
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: link.name,
            res_model: link.model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: link.domain,
        });
    }

    mineFigures(mine) {
        return [
            { key: "approvals", label: _t("Waiting for your approval"), value: mine.approvals, link: mine.approvals_link, icon: "checklist", tone: TONES.warning },
            { key: "reviews", label: _t("Documents to review"), value: mine.reviews, link: mine.reviews_link, icon: "article", tone: TONES.info },
            { key: "my_requests", label: _t("Your requests"), value: mine.requests, link: mine.requests_link, icon: "forum", tone: TONES.primary },
            { key: "my_cost", label: _t("Your cost"), value: mine.cost, icon: "payments", tone: TONES.success },
        ];
    }

    teamFigures(team) {
        return [
            { key: "requests", label: _t("Requests"), value: team.requests, link: team.requests_link, icon: "forum", tone: TONES.primary },
            { key: "users", label: _t("Active users"), value: team.users, icon: "group", tone: TONES.info },
            { key: "cost", label: _t("Cost"), value: team.cost, icon: "payments", tone: TONES.success },
            { key: "failures", label: _t("Failed requests"), value: `${team.failure_percent}%`, link: team.failures_link, icon: "error", tone: TONES.danger },
            { key: "seconds", label: _t("Average answer time"), value: _t("%s s", team.seconds), icon: "schedule", tone: TONES.warning },
            { key: "local", label: _t("Kept on local models"), value: `${team.local_percent}%`, icon: "database", tone: TONES.primary },
        ];
    }

    topLists(team) {
        return [
            { key: "users", title: _t("Most active users"), rows: team.top_users, color: "bg-primary" },
            { key: "models", title: _t("Most used models"), rows: team.top_models, color: "bg-info" },
            { key: "assistants", title: _t("Most used assistants"), rows: team.top_assistants, color: "bg-success" },
        ];
    }

    actionStats(actions) {
        return [
            { key: "done", label: _t("Done"), value: actions.done },
            { key: "pending", label: _t("Waiting"), value: actions.pending },
            { key: "rejected", label: _t("Rejected"), value: actions.rejected },
            { key: "undone", label: _t("Undone"), value: actions.undone },
        ];
    }

    rowWidth(row, rows) {
        const highest = Math.max(...rows.map((other) => other.requests), 1);
        return `width: ${Math.round((100 * row.requests) / highest)}%`;
    }

    feedbackWidth(feedback) {
        const total = feedback.up + feedback.down;
        return `width: ${total ? Math.round((100 * feedback.up) / total) : 0}%`;
    }

    issueTone(issue) {
        return ISSUE_TONES[issue.state] || ISSUE_TONES.warning;
    }

    newConversation() {
        return this.assistant.open({ newConversation: true });
    }

    async openConversation(conversation) {
        await this.assistant.open();
        await this.assistant.openConversation(conversation.id);
    }

    barColor(budget) {
        return BAR_COLORS[budget.state] || BAR_COLORS.ok;
    }

    barWidth(budget) {
        return `width: ${Math.min(budget.percent, 100)}%`;
    }

    issueColor(issue) {
        return ISSUE_COLORS[issue.state] || ISSUE_COLORS.warning;
    }

    issueIcon(issue) {
        return ISSUE_ICONS[issue.state] || ISSUE_ICONS.warning;
    }
}

registry.category("actions").add("ai_kit_community.dashboard", DashboardAction);
