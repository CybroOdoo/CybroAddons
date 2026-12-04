/**
 * Nestora shop grid / list switch.
 *
 * Lets the visitor show the shop products as a grid or as a list by toggling
 * the standard layout classes of the products grid. The default layout is the
 * one set in the website builder and the visitor's choice is remembered in the
 * browser. The interaction only runs on the public site, so the layout saved
 * by the website builder is never changed.
 */
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

const STORAGE_KEY = "theme_nestora_home_decor.shop_layout";
const LAYOUT_CLASSES = {
    catalog: "o_wsale_products_opt_layout_catalog",
    list: "o_wsale_products_opt_layout_list",
};

export class NestoraShopLayoutSwitch extends Interaction {
    static selector = "#o_wsale_container:has(.o_nestora_layout_switch)";
    dynamicContent = {
        ".o_nestora_layout_btn": {
            "t-on-click": this.onLayoutClick,
            "t-att-class": (el) => ({ active: el.dataset.layout === this.layout }),
            "t-att-aria-pressed": (el) => String(el.dataset.layout === this.layout),
        },
        "#o_wsale_products_grid": {
            "t-att-class": () => ({
                [LAYOUT_CLASSES.catalog]: this.layout === "catalog",
                [LAYOUT_CLASSES.list]: this.layout === "list",
            }),
        },
    };

    setup() {
        const gridEl = this.el.querySelector("#o_wsale_products_grid");
        const defaultLayout = gridEl?.classList.contains(LAYOUT_CLASSES.list) ? "list" : "catalog";
        const savedLayout = browser.localStorage.getItem(STORAGE_KEY);
        this.layout = savedLayout in LAYOUT_CLASSES ? savedLayout : defaultLayout;
    }

    /**
     * Apply the clicked layout and remember it for the next visits.
     *
     * @param {MouseEvent} ev
     */
    onLayoutClick(ev) {
        this.layout = ev.currentTarget.dataset.layout;
        browser.localStorage.setItem(STORAGE_KEY, this.layout);
    }
}

registry
    .category("public.interactions")
    .add("theme_nestora_home_decor.shop_layout_switch", NestoraShopLayoutSwitch);
