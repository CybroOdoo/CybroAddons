/**
 * Nestora bag drawer.
 *
 * The header bag opens the current cart in a side panel, as in the Nestora
 * design. Quantities go through the standard eCommerce cart route, so prices,
 * taxes and the header counter stay those of Odoo. The cart page and links
 * opened in a new tab keep their normal behaviour.
 */
import { markup } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { setElementContent } from "@web/core/utils/html";
import { Interaction } from "@web/public/interaction";
import { updateCartBadge } from "@theme_nestora_home_decor/js/cart_badge";

export class NestoraCartDrawer extends Interaction {
    static selector = "#o_nestora_cart_drawer";
    dynamicContent = {
        _document: {
            "t-on-click": this.onDocumentClick,
        },
        _root: {
            "t-on-show.bs.offcanvas": this.loadCart,
        },
        ".o_nestora_drawer_content": {
            "t-on-click": this.locked(this.onContentClick, true),
        },
    };

    setup() {
        this.contentEl = this.el.querySelector(".o_nestora_drawer_content");
    }

    /**
     * Open the drawer instead of going to the cart page from the header bag.
     *
     * @param {MouseEvent} ev
     */
    onDocumentClick(ev) {
        const linkEl = ev.target.closest(".o_wsale_my_cart a[href^='/shop/cart']");
        if (
            !linkEl ||
            ev.ctrlKey ||
            ev.metaKey ||
            ev.shiftKey ||
            window.location.pathname.includes("/shop/cart")
        ) {
            return;
        }
        ev.preventDefault();
        window.Offcanvas.getOrCreateInstance(this.el).show();
    }

    /**
     * Load the lines and subtotal of the current cart into the drawer.
     */
    async loadCart() {
        const data = await this.waitFor(rpc("/theme_nestora_home_decor/cart_drawer"));
        setElementContent(this.contentEl, markup(data.html));
    }

    /**
     * Change the quantity of a line (0 removes it) and refresh the drawer.
     *
     * @param {MouseEvent} ev
     */
    async onContentClick(ev) {
        const buttonEl = ev.target.closest("button[data-line-id]");
        if (!buttonEl) {
            return;
        }
        const data = await this.waitFor(
            rpc("/shop/cart/update", {
                line_id: parseInt(buttonEl.dataset.lineId),
                product_id: parseInt(buttonEl.dataset.productId),
                quantity: Math.max(parseInt(buttonEl.dataset.quantity), 0),
            })
        );
        updateCartBadge(data.cart_quantity);
        await this.waitFor(this.loadCart());
    }
}

registry.category("public.interactions").add("theme_nestora_home_decor.cart_drawer", NestoraCartDrawer);
