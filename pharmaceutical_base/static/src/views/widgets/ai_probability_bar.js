import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Clickable progress bar displaying the AI Passing Probability (%).
 * Clicking the bar opens the point-by-point AI Verification Analysis wizard.
 */
export class PharmaAiProbabilityBar extends Component {
    static template = "pharmaceutical_base.PharmaAiProbabilityBar";
    props = useProps({
        ...standardFieldProps,
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
    }

    get probability() {
        const raw = Number(this.props.record.data[this.props.name] || 0);
        return Math.max(0, Math.min(100, Math.round(raw)));
    }

    get barWidthStyle() {
        const pct = this.probability;
        return `width: ${pct}%;`;
    }

    get barColorClass() {
        const pct = this.probability;
        if (pct >= 75) {
            return "bg-success";
        }
        if (pct >= 45) {
            return "bg-warning";
        }
        return "bg-danger";
    }

    get badgeClass() {
        const pct = this.probability;
        if (pct >= 75) {
            return "text-bg-success";
        }
        if (pct >= 45) {
            return "text-bg-warning";
        }
        return "text-bg-danger";
    }

    async onClick() {
        const resId = this.props.record.resId;
        if (!resId) {
            return;
        }
        const action = await this.orm.call(
            this.props.record.resModel,
            "action_open_ai_analysis_wizard",
            [[resId]],
        );
        if (action) {
            if (action.type === "ir.actions.act_window" && !action.views) {
                action.views = [[false, "form"]];
            }
            await this.action.doAction(action);
        }
    }

    onKeydown(ev) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.onClick();
        }
    }
}

export const pharmaAiProbabilityBar = {
    component: PharmaAiProbabilityBar,
    supportedTypes: ["float", "integer"],
};

registry.category("fields").add("pharma_ai_probability_bar", pharmaAiProbabilityBar);

