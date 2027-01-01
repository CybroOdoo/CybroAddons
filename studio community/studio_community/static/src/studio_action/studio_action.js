import { Component, onMounted, onWillDestroy, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { rpcBus } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { StudioAccess } from "../access/studio_access";
import { StudioEditor } from "../editor/studio_editor";
import { StudioHome } from "../home/studio_home";
import { StudioMenus } from "../menus/studio_menus";
import { StudioModels } from "../models/studio_models";
import { STUDIO_ACTION_TAG } from "../systray/studio_systray";

const BODY_CLASS = "o_studio_community_open";

/**
 * @param {string} [url]
 * @returns {string|null} the url when it leads to a page of this database
 */
function getSameOriginUrl(url) {
    if (!url || typeof url !== "string") {
        return null;
    }
    try {
        const parsed = new URL(url, browser.location.origin);
        return parsed.origin === browser.location.origin ? parsed.href : null;
    } catch {
        return null;
    }
}

/**
 * Root of Studio. It owns the navigation between the screens and what is
 * shared between them: whether something was changed, and how to leave.
 */
export class StudioAction extends Component {
    static template = "studio_community.StudioAction";
    static components = { StudioAccess, StudioEditor, StudioHome, StudioMenus, StudioModels };
    props = useProps(standardActionServiceProps);

    setup() {
        this.action = useService("action");
        this.menu = useService("menu");
        const params = this.props.action.params || {};
        this.originUrl = getSameOriginUrl(params.origin_url);
        this.state = proxy({
            screen: params.model ? "editor" : "home",
            target: params.model
                ? {
                      model: params.model,
                      viewType: params.view_type || "form",
                      viewId: params.view_id || false,
                      actionId: params.action_id || false,
                  }
                : null,
            isDirty: false,
        });
        this.navigate = this.navigate.bind(this);
        this.markDirty = this.markDirty.bind(this);
        this.close = this.close.bind(this);
        onMounted(() => document.body.classList.add(BODY_CLASS));
        onWillDestroy(() => document.body.classList.remove(BODY_CLASS));
    }

    /**
     * @param {"home"|"editor"|"menus"|"models"|"access"} screen
     * @param {Object|null} target what the screen works on, e.g. a model
     */
    navigate(screen, target = null) {
        this.state.screen = screen;
        this.state.target = target;
    }

    /** To call after any change: cached views, actions and menus are stale. */
    markDirty() {
        this.state.isDirty = true;
        rpcBus.trigger("CLEAR-CACHES");
    }

    /**
     * Build a safe Odoo 20 URL for the active editor target.
     * @returns {string|null}
     */
    getTargetUrl() {
        const target = this.state.target;
        if (this.state.screen === "editor" && target) {
            // a model alone is not enough for the web client to open a view
            if (target.actionId) {
                return `/odoo/action-${target.actionId}`;
            }
        }
        return null;
    }

    /**
     * Leave Studio. Customisations change the models and views the web client
     * already loaded, so the page is reloaded when something was changed.
     * @param {{ preview?: boolean }} [options]
     */
    async close(options = {}) {
        const targetUrl = this.getTargetUrl();
        if (options?.preview && targetUrl) {
            browser.location.assign(targetUrl);
            return;
        }
        if (this.state.isDirty || !this.originUrl) {
            browser.location.assign(this.originUrl || targetUrl || "/odoo");
            return;
        }
        try {
            await this.action.restore();
        } catch {
            browser.location.assign(this.originUrl || targetUrl || "/odoo");
        }
    }
}

registry.category("actions").add(STUDIO_ACTION_TAG, StudioAction);
