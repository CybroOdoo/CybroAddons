import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { formatFloat } from "@web/core/utils/numbers";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/** One answer step by step: what was sent to the model, what it answered, which tools ran. */
const STATE_LABELS = {
    done: _t("Done"),
    failed: _t("Failed"),
    pending: _t("Waiting for approval"),
    rejected: _t("Rejected"),
    cancelled: _t("Not carried out"),
    undone: _t("Undone"),
};
const LIMIT_LABELS = { steps: _t("step limit"), tokens: _t("token limit"), time: _t("time limit") };

export class TraceAction extends Component {
    static template = "ai_kit_community.TraceAction";

    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ trace: null, error: "", open: {} });
        onWillStart(async () => {
            const messageId = this.props.action.params?.message_id;
            if (!messageId) {
                this.state.error = "missing";
                return;
            }
            try {
                this.state.trace = await this.orm.call("ai.kit.message", "get_trace", [[messageId]]);
            } catch (error) {
                this.state.error = error?.data?.message || "error";
            }
        });
    }

    toggle(index) {
        this.state.open[index] = !this.state.open[index];
    }

    stateLabel(step) {
        return STATE_LABELS[step.state] || step.state;
    }

    summary() {
        const { trace } = this.state;
        return [
            _t("%s steps", trace.steps.length),
            _t("%s tokens", trace.tokens),
            _t("cost %s", this.cost(trace.cost)),
            _t("%s s", this.seconds(trace.duration_ms)),
        ];
    }

    limitLabel() {
        const limit = this.state.trace.limit_hit;
        return _t("Stopped by a limit: %s", LIMIT_LABELS[limit] || limit);
    }

    stepMeta(step) {
        const time = _t("%s s", this.seconds(step.duration_ms));
        return step.kind === "model" ? _t("%(tokens)s tokens · %(time)s", { tokens: step.tokens, time }) : time;
    }

    asksFor(step) {
        return _t("asks for %s", step.tools);
    }

    seconds(milliseconds) {
        return formatFloat((milliseconds || 0) / 1000, { digits: [0, 2] });
    }

    cost(amount) {
        return formatFloat(amount || 0, { digits: [0, 4] });
    }
}

registry.category("actions").add("ai_kit_community.trace", TraceAction);
