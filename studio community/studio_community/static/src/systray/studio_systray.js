import { Component, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { StudioIcon } from "../icon/studio_icon";
import { VIEW_TYPES } from "../utils/field_types";

export const STUDIO_ACTION_TAG = "studio_community.studio";

export class StudioCommunitySystray extends Component {
    static template = "studio_community.StudioCommunitySystray";
    static components = { StudioIcon };
    props = useProps({});

    setup() {
        this.action = useService("action");
    }

    /**
     * Open Studio on what the user is looking at: the view of the current
     * window action, or the Studio home otherwise.
     */
    onClick() {
        const controller = this.action.currentController;
        const action = controller?.action;
        if (action?.tag === STUDIO_ACTION_TAG) {
            return;
        }
        const params = { origin_url: browser.location.href };
        if (action?.type === "ir.actions.act_window" && action.res_model) {
            const currentType = controller.view?.type;
            const viewType = VIEW_TYPES.some((view) => view.type === currentType)
                ? currentType
                : "form";
            const view = (action.views || []).find(([, type]) => type === viewType);
            Object.assign(params, {
                model: action.res_model,
                view_type: viewType,
                view_id: view?.[0] || false,
                action_id: action.id || false,
            });
        }
        this.action.doAction({
            type: "ir.actions.client",
            tag: STUDIO_ACTION_TAG,
            name: _t("Studio"),
            params,
        });
    }
}

registry.category("systray").add(
    "studio_community.systray",
    { Component: StudioCommunitySystray, isDisplayed: () => Boolean(session.studio_community_is_admin) },
    { sequence: 5 }
);
