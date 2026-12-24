import { router } from "@web/core/browser/router";

/**
 * Describe the document currently open in the web client, if any.
 *
 * @param {Object} actionService
 * @returns {{ resModel: string, resId: number, label: string } | null}
 */
export function getRecordContext(actionService) {
    const controller = actionService.currentController;
    const action = controller?.action;
    if (!action || action.type !== "ir.actions.act_window" || !action.res_model) {
        return null;
    }
    const resId = controller.currentState?.resId || controller.props?.resId || router.current.resId;
    if (!Number.isInteger(resId) || resId <= 0) {
        return null;
    }
    const viewType = controller.view?.type || controller.props?.type || router.current.view_type;
    if (viewType && viewType !== "form") {
        return null;
    }
    return {
        resModel: action.res_model,
        resId,
        label: controller.displayName || action.name || action.res_model,
    };
}
