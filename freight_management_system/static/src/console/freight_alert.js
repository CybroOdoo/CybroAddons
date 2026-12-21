import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { UncaughtPromiseError } from "@web/core/errors/error_service";
import { RPCError } from "@web/core/network/rpc";

/**
 * The console's own notice: why an action was refused ("This cannot be done yet", "You are not allowed to do this"),
 * in the console's look instead of Odoo's plain alert box.
 *   tone: "warn" (not possible yet) or "down" (not allowed)
 *   lines: what was refused, one per line (shown as a small list)
 */
export class FreightAlert extends Component {
    static template = "freight_management_system.FreightAlert";
    static components = { Dialog };
    props = useProps();

    get tone() {
        return this.props.tone === "down" ? "down" : "warn";
    }

    get icon() {
        return this.tone === "down" ? "fa-lock" : "fa-exclamation-triangle";
    }

    get paragraphs() {
        return (this.props.body || "").split(/\n{2,}/).map((p) => p.trim()).filter(Boolean);
    }

    get lines() {
        return this.props.lines || [];
    }

    get okLabel() {
        return this.props.okLabel || _t("Got it");
    }
}

/** The plain notice for a refused access: no model names, groups or record ids. */
export function accessDeniedProps(body) {
    return {
        title: _t("Access not available"),
        body: body || _t("You don't have permission to view this record. Please contact your manager if you need access."),
        tone: "down",
        okLabel: _t("OK"),
    };
}

/**
 * Inside the console only (wizards and records it opens included), an AccessError opens the console's notice instead
 * of Odoo's technical dialog. The backend elsewhere keeps the standard one. The full error stays in the browser console.
 */
function freightAccessErrorHandler(env, error, originalError) {
    if (!(error instanceof UncaughtPromiseError) || !(originalError instanceof RPCError)) {
        return false;
    }
    if (!(originalError.exceptionName || "").endsWith("AccessError")) {
        return false;
    }
    const tag = env.services.action?.currentController?.action?.tag;
    if (tag !== "freight_management_system.console") {
        return false;
    }
    error.unhandledRejectionEvent?.preventDefault();
    console.error("Access error (hidden from the user):", originalError.data?.message, originalError);
    env.services.dialog.add(FreightAlert, accessDeniedProps());
    return true;
}
registry.category("error_handlers").add("freightAccessErrorHandler", freightAccessErrorHandler, { sequence: 90 });
