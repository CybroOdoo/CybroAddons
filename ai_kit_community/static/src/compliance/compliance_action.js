import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const ICONS = { ok: "check_circle", info: "info", warning: "warning", danger: "error" };
const LABELS = { ok: _t("In order"), info: _t("For information"), warning: _t("Needs attention"), danger: _t("Problem") };
const COLORS = { ok: "text-success", info: "text-info", warning: "text-warning", danger: "text-danger" };

/** Facts about how AI is used here, for whoever answers for it in the organisation. */
export class ComplianceAction extends Component {
    static template = "ai_kit_community.ComplianceAction";

    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ data: null });
        onWillStart(async () => {
            this.state.data = await this.orm.call("ai.kit.governance", "get_compliance", []);
        });
    }

    icon(check) {
        return ICONS[check.state] || ICONS.info;
    }

    stateLabel(check) {
        return LABELS[check.state] || LABELS.info;
    }

    color(check) {
        return COLORS[check.state] || COLORS.info;
    }
}

registry.category("actions").add("ai_kit_community.compliance", ComplianceAction);
