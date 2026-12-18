import { WebClient } from "@web/webclient/webclient";
import { patch } from "@web/core/utils/patch";
import { proxy } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { render } from "@web/owl2/utils";
import { getMenuIcon } from "./sidebar/menu_icons";

/*
 * Lets an app whose root menu has no children of its own (a standalone
 * launcher/dashboard action, e.g. medico_hospital_management's "Quick Access")
 * show another app's menu tree in the sidebar instead of an empty rail.
 * Entries: <xmlid of the app being viewed> -> <xmlid of the app whose menus
 * to show>. Any module can register here without depending on this theme -
 * an unused registry category is inert.
 */
const sidebarMenuSourceRegistry = registry.category("medico_hospital_theme.sidebar_menu_source");

// localStorage key remembering the user's last sidebar collapse choice
// across page loads (per browser, not per user/db - it's a pure UI
// preference, so there's no server round-trip or model behind it).
const SIDEBAR_COLLAPSED_KEY = "medico_hospital_theme.sidebar_collapsed";

/*
 * menuService reads/writes plain closure variables (see menu_service.js),
 * not OWL reactive state, so nothing tells WebClient's own render to
 * re-run once menus finish loading (unlike NavBar, which explicitly
 * listens for this same event and re-renders itself). Without this,
 * the medico_hospital_theme.Sidebar t-call inserted into web.WebClient (see
 * webclient_patch.xml) permanently sees "no current app" from the very
 * first, pre-menu-load render and never gets a chance to show anything.
 */
patch(WebClient.prototype, {
    setup() {
        super.setup();
        this.env.bus.addEventListener("MENUS:APP-CHANGED", () => render(this));

        // Sidebar collapse/expand (see medico_hospital_theme.Sidebar in sidebar.xml
        // and the ".o_hospital_sidebar_collapsed" rules in sidebar.scss /
        // backend_theme.scss). Restored from localStorage so the choice
        // survives refreshes.
        this.hospitalSidebar = proxy({
            collapsed: browser.localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "1",
            searchQuery: "",
        });
    },

    /*
     * Submenus have no web_icon of their own, so the sidebar resolves one
     * from the theme's own map (see sidebar/menu_icons.js). Exposed as a
     * method so the t-call'd Sidebar templates can reach it via "this".
     */
    hospitalMenuIcon(menu) {
        return getMenuIcon(menu);
    },

    /*
     * Menu tree rendered in the sidebar for `currentApp`: its own children,
     * unless a registry entry redirects it to another app's (and that app
     * is one the current user can actually see - getApps() is already
     * access-filtered, so a hidden source app silently falls back).
     */
    hospitalSidebarTree(currentApp) {
        let app = currentApp;
        const sourceXmlid = sidebarMenuSourceRegistry.get(currentApp.xmlid, null);
        if (sourceXmlid) {
            const source = this.menuService.getApps().find((a) => a.xmlid === sourceXmlid);
            if (source) {
                app = source;
            }
        }
        return this.menuService.getMenuAsTree(app.id).childrenTree;
    },

    /**
     * Search actionable menu entries across apps visible to the current user.
     * @returns {{ menu: object, app: object }[]} matching menu entries
     */
    hospitalMenuSearchResults() {
        const query = this.hospitalSidebar.searchQuery.trim().toLocaleLowerCase();
        if (!query) {
            return [];
        }

        const results = [];
        const visit = (menu, app, ancestors = []) => {
            const path = [...ancestors, menu.name].filter(Boolean);
            if (menu.childrenTree?.length) {
                for (const child of menu.childrenTree) {
                    visit(child, app, path);
                }
                return;
            }
            const searchable = [...path, app.name].join(" ").toLocaleLowerCase();
            if (searchable.includes(query)) {
                results.push({ menu, app, path: path.join(" / ") });
            }
        };

        for (const app of this.menuService.getApps()) {
            const tree = this.menuService.getMenuAsTree(app.id);
            for (const menu of tree.childrenTree || []) {
                visit(menu, app);
            }
        }
        return results.slice(0, 30);
    },

    selectHospitalMenuSearchResult(menu) {
        this.menuService.selectMenu(menu);
        this.hospitalSidebar.searchQuery = "";
    },

    toggleHospitalSidebar() {
        this.hospitalSidebar.collapsed = !this.hospitalSidebar.collapsed;
        browser.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, this.hospitalSidebar.collapsed ? "1" : "0");
    },

    /*
     * Kept as real methods (called from medico_hospital_theme.Sidebar's app-board
     * markup as plain one-liners, e.g. "(ev) => this.resetAppBoard(ev)")
     * rather than written inline as multi-statement t-on attribute strings:
     * QWeb's inline event-handler compilation mangled the multi-statement
     * versions in a way that left plain DOM calls like ".closest(...)"
     * returning undefined instead of throwing, in a way that regular
     * JS methods it eventually calls into never do.
     */
    resetAppBoard(ev) {
        const board = ev.target.closest(".o_hospital_app_switcher").querySelector(".o_hospital_app_board");
        board.querySelector(".o_hospital_app_board_search").value = "";
        for (const tile of board.querySelectorAll(".o_hospital_app_tile")) {
            tile.style.display = "";
        }
        // Full-screen launcher: ready to type as soon as it opens.
        requestAnimationFrame(() => {
            if (board.classList.contains("show")) {
                board.querySelector(".o_hospital_app_board_search").focus();
            }
        });
    },

    filterAppBoard(ev) {
        const query = ev.target.value.trim().toLowerCase();
        const board = ev.target.closest(".o_hospital_app_board");
        for (const tile of board.querySelectorAll(".o_hospital_app_tile")) {
            const name = tile.querySelector(".o_hospital_app_tile_name").textContent.toLowerCase();
            tile.style.display = name.includes(query) ? "" : "none";
        }
    },
});
