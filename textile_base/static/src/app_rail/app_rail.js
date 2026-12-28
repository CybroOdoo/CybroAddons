import { Component, proxy, useListener } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";
import { TextileAppGrid } from "../app_grid/app_grid";

export class TextileAppRail extends Component {
    static template = "textile_base.AppRail";

    setup() {
        this.menuService = useService("menu");
        this.ui = useService("ui");
        this.state = proxy({
            activeAppId: this.menuService.getCurrentApp()?.id || null,
        });

        useListener(this.env.bus, "MENUS:APP-CHANGED", () => {
            this.state.activeAppId = this.menuService.getCurrentApp()?.id || null;
        });
    }

    get apps() {
        return this.menuService.getApps();
    }

    isActive(app) {
        const current = this.menuService.getCurrentApp();
        return (current?.id ?? this.state.activeAppId) === app.id;
    }

    getAppInitials(app) {
        const name = (app.name || "?").trim();
        return name.slice(0, 2).toUpperCase();
    }

    getAppHref(app) {
        if (!app.actionID) {
            return `#menu_id=${app.id}`;
        }
        return `/odoo/${app.actionPath || "action-" + app.actionID}`;
    }

    async onAppClick(app) {
        this.state.activeAppId = app.id;
        await this.menuService.selectMenu(app);
    }
}

patch(WebClient, {
    components: {
        ...WebClient.components,
        TextileAppRail,
        TextileAppGrid,
    },
});

