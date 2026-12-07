/** @odoo-module */

export const DASHBOARD_ACTION = "barcode_for_community.custom_barcode_action";

/**
 * Go back to the previous screen of the action stack, or to the barcode
 * dashboard when there is none or it cannot be restored.
 *
 * `window.history` is not used on purpose: after a page reload it may leave
 * Odoo entirely, while the action service restores the previous screen from
 * the URL. `config.historyBack()` is not used either: it drops the restore
 * promise, so a screen that cannot be rebuilt from the URL (e.g. an old link)
 * ends in an uncaught "virtual controller whose state is invalid" error.
 *
 * @param {import("@odoo/owl").Component} component
 */
export async function goBackOrDashboard(component) {
    const action = component.env.services.action;
    const previous = component.env.config?.breadcrumbs?.at(-2);
    if (previous?.jsId) {
        try {
            return await action.restore(previous.jsId);
        } catch {
            // fall back to the dashboard below
        }
    }
    return action.doAction(DASHBOARD_ACTION, { clearBreadcrumbs: true });
}
