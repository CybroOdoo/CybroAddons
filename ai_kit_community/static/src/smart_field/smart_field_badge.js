import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { useLayoutEffect } from "@web/owl2/utils";

/**
 * Shown under a field filled by AI: where the value comes from, whether it is
 * out of date, and the buttons to generate it again or protect it.
 */
export class SmartFieldBadge extends Component {
    static template = "ai_kit_community.SmartFieldBadge";

    props = useProps({
        record: t.object(),
        readonly: t.boolean().optional(),
        smartFieldId: t.number(),
        fieldName: t.string(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({ info: null, isLoading: false });
        useLayoutEffect(
            () => {
                this.load();
            },
            () => [this.props.record.resId, this.props.record.data.write_date?.ts]
        );
    }

    async load() {
        const resId = this.props.record.resId;
        // People without access to AI Kit see the form as if the badge was not there.
        if (!resId || !session.ai_kit_community_enabled) {
            this.state.info = null;
            return;
        }
        this.state.info = await this.orm.call("ai.kit.smart.field", "get_state", [[this.props.smartFieldId], resId]);
    }

    async generate() {
        this.state.isLoading = true;
        try {
            // Unsaved edits would be overwritten by the reload that shows the new value.
            if (await this.props.record.save()) {
                this.state.info = await this.orm.call("ai.kit.smart.field", "action_generate", [
                    [this.props.smartFieldId],
                    this.props.record.resId,
                ]);
                await this.props.record.load();
            }
        } finally {
            this.state.isLoading = false;
        }
    }

    async toggleLock() {
        this.state.info = await this.orm.call("ai.kit.smart.field", "set_lock", [
            [this.props.smartFieldId],
            this.props.record.resId,
            !this.state.info.is_locked,
        ]);
    }
}

registry.category("view_widgets").add("ai_kit_smart_field", {
    component: SmartFieldBadge,
    extractProps: ({ attrs }) => ({
        smartFieldId: Number(attrs.smart_field),
        fieldName: attrs.field,
    }),
});
