/** @odoo-module **/

/**
 * Helpers for list boards that can switch to a kanban (Appointments, OPD
 * Consultations): remembering the chosen view, and the small labels every
 * kanban card / lane uses. The markup is xml/board_view_switch.xml plus each
 * board's own lanes; the styles are in scss/list_board.scss (hms-kb-*).
 */

import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { todayStr, formatLocalDate } from "../components/hospital_dashboard/dashboard_common";

// Each lane shows its most recent records; its header still counts them all.
export const KANBAN_LIMIT = 50;

/** The view last chosen on this board, in this browser ("list" by default). */
export function storedViewMode(key) {
    try {
        return browser.localStorage.getItem(key) === "kanban" ? "kanban" : "list";
    } catch {
        // Storage can be unavailable (private window, blocked site data).
        return "list";
    }
}

export function storeViewMode(key, mode) {
    try {
        browser.localStorage.setItem(key, mode);
    } catch {
        // Not remembered - the board still works.
    }
}

/** "Today" or "Oct 22" - a card's date while browsing all dates. */
export function kanbanCardDate(raw) {
    if (!raw) return "";
    if (raw === todayStr()) return _t("Today");
    const [y, m, d] = String(raw).split("-").map(Number);
    return formatLocalDate(new Date(y, m - 1, d), { month: "short", day: "numeric" });
}

/** Note under a lane that holds more records than it shows. */
export function kanbanMoreLabel(lane) {
    return _t("Showing %(shown)s of %(total)s - pick a date or search to narrow it down.", {
        shown: lane.rows.length,
        total: lane.count,
    });
}
