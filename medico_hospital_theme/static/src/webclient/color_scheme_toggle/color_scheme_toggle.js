import { Component } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { cookie } from "@web/core/browser/cookie";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";

/*
 * Light/dark switch in the top bar. The scheme is chosen server side when
 * the page is rendered (ir.http.color_scheme, see models/ir_http.py, picks
 * web.assets_web_dark over web.assets_web), so switching sets the cookie it
 * reads and reloads. In Odoo Enterprise (web_enterprise), ColorSchemePlugin
 * syncs the cookie from user.settings.color_scheme on boot, so we also
 * persist the choice via user.setUserSettings when that setting exists.
 */
export class ColorSchemeToggle extends Component {
    static template = "medico_hospital_theme.ColorSchemeToggle";

    get isDark() {
        if (user.settings && ["light", "dark"].includes(user.settings.color_scheme)) {
            return user.settings.color_scheme === "dark";
        }
        return cookie.get("color_scheme") === "dark";
    }

    get label() {
        return this.isDark ? _t("Switch to light mode") : _t("Switch to dark mode");
    }

    async toggle() {
        const nextScheme = this.isDark ? "light" : "dark";
        cookie.set("color_scheme", nextScheme);
        if (user.settings && "color_scheme" in user.settings) {
            await user.setUserSettings("color_scheme", nextScheme);
        }
        browser.location.reload();
    }
}

registry
    .category("systray")
    .add("medico_hospital_theme.color_scheme_toggle", { Component: ColorSchemeToggle }, { sequence: 1 });
