import { proxy } from "@odoo/owl";
import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

/**
 * There is no registry-based extension point for Chatter buttons in Odoo 20
 * (unlike mail.thread_actions for Discuss) — core addons that add one, e.g.
 * cloud_storage, do it the same way: patch the component and t-inherit its
 * template.
 */
patch(Chatter.prototype, {
    setup() {
        super.setup(...arguments);
        this.wacloudOrm = useService("orm");
        this.wacloudActionService = useService("action");
        this.wacloudState = proxy({ hasAccess: false });
        user.hasGroup("whatsapp_community.whatsapp_community_group_user").then((hasAccess) => {
            this.wacloudState.hasAccess = hasAccess;
        });
    },

    wacloudCanSend() {
        return (
            this.wacloudState.hasAccess &&
            Boolean(this.state.thread) &&
            this.state.thread.model !== "discuss.channel"
        );
    },

    async wacloudSend() {
        if (!this.state.thread || !this.state.thread.id) {
            return;
        }
        const action = await this.wacloudOrm.call(
            this.state.thread.model,
            "action_wacloud_send",
            [this.state.thread.id]
        );
        if (action) {
            this.wacloudActionService.doAction(action);
        }
    },
});
