/**
 * Cart counter of the header, updated after a drawer changed the cart.
 *
 * The standard `updateCartNavBar` also redraws the cart page and fails on any
 * other page, where the drawers are used. Each header badge listens for the new
 * quantity, so the drawers do not have to look the badges up in the page.
 */
import { EventBus } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

const cartBadgeBus = new EventBus();

/**
 * Show the new cart quantity; the cart page is reloaded to show its new lines.
 *
 * @param {number} quantity
 */
export function updateCartBadge(quantity) {
    browser.sessionStorage.setItem("website_sale_cart_quantity", quantity);
    cartBadgeBus.trigger("quantity", { quantity });
    if (browser.location.pathname.includes("/shop/cart")) {
        browser.location.reload();
    }
}

export class NestoraCartBadge extends Interaction {
    static selector = ".my_cart_quantity";

    start() {
        this.addListener(cartBadgeBus, "quantity", this.onQuantity);
    }

    /**
     * Write the quantity on this badge and show the bag once it holds something.
     *
     * @param {CustomEvent} ev
     */
    onQuantity(ev) {
        const { quantity } = ev.detail;
        this.el.textContent = quantity;
        this.el.classList.toggle("d-none", !quantity);
        if (quantity) {
            this.el.closest(".o_wsale_my_cart")?.classList.remove("d-none");
        }
    }
}

registry.category("public.interactions").add("theme_nestora_home_decor.cart_badge", NestoraCartBadge);
