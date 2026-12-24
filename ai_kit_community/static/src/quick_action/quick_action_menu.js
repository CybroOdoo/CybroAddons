import { Component, proxy } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

const cache = new Map();

/**
 * Quick actions of a model, loaded once per page.
 *
 * @param {Object} orm
 * @param {string} resModel
 * @returns {Promise<{ id: number, name: string, prompt: string }[]>}
 */
export function loadQuickActions(orm, resModel) {
    if (!cache.has(resModel)) {
        cache.set(
            resModel,
            orm.call("ai.kit.quick.action", "get_for_model", [resModel]).catch(() => {
                cache.delete(resModel);
                return [];
            })
        );
    }
    return cache.get(resModel);
}

export function clearQuickActionCache() {
    cache.clear();
}

/** Entries of the form's action menu that hand the open record to the assistant with a ready-made request. */
export class QuickActionMenu extends Component {
    static template = "ai_kit_community.QuickActionMenu";
    static components = { DropdownItem };

    setup() {
        this.orm = useService("orm");
        this.assistant = useService("ai_kit_community.assistant");
        this.action = useService("action");
        this.state = proxy({ actions: [] });
        loadQuickActions(this.orm, this.env.searchModel.resModel).then((actions) => {
            this.state.actions = actions;
        });
    }

    async run(action) {
        if (action.kind === "requirement_check") {
            // Opens a form to review the requirements first; nothing is sent to a model yet.
            const { resModel } = this.env.searchModel;
            return this.action.doAction(
                await this.orm.call("ai.kit.requirement.check", "open_for", [resModel, this.env.model.root.resId])
            );
        }
        return this.assistant.open({
            prompt: action.prompt,
            send: true,
            newConversation: true,
            assistantId: action.assistant_id || null,
        });
    }
}

registry.category("cogMenu").add(
    "ai_kit_community.quick_actions",
    {
        Component: QuickActionMenu,
        groupNumber: 5,
        isDisplayed: async (env) => {
            if (
                !session.ai_kit_community_enabled ||
                env.config.viewType !== "form" ||
                !env.searchModel?.resModel ||
                !env.model?.root?.resId
            ) {
                return false;
            }
            return (await loadQuickActions(env.services.orm, env.searchModel.resModel)).length > 0;
        },
    },
    { sequence: 6 }
);
