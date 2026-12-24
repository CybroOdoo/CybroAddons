import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class DataFlowAction extends Component {
    static template = "ai_kit_community.DataFlowAction";

    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ data: null });
        onWillStart(async () => {
            this.state.data = await this.orm.call("ai.kit.provider", "get_data_flow", []);
        });
    }
}

registry.category("actions").add("ai_kit_community.data_flow", DataFlowAction);
