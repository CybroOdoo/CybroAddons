import { rpcBus } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

/**
 * Knows on which models a document can have an approval, so that opening any
 * other form costs nothing. The list comes with the page; a model whose first
 * approval starts later is added when the server names it in an action.
 */
export const approvalStatusService = {
    dependencies: ["orm"],
    start(env, { orm }) {
        const models = new Set(session.approval_management_models || []);
        rpcBus.addEventListener("RPC:RESPONSE", ({ detail }) => {
            const { params, context } = detail.result || {};
            const model =
                params?.approval_management_model || context?.approval_management_model;
            if (model) {
                models.add(model);
            }
        });
        return {
            /**
             * @param {string} resModel
             * @param {number|false} resId
             * @returns {Promise<Object[]>} what the status panel shows
             */
            async load(resModel, resId) {
                if (!resId || !models.has(resModel)) {
                    return [];
                }
                return orm.silent.call("approval.management.request", "get_document_status", [
                    resModel,
                    resId,
                ]);
            },
        };
    },
};

registry.category("services").add("approval_status", approvalStatusService);
