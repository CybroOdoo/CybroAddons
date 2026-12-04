/**
 * Framely cart drawer.
 *
 * Opens the current cart in a side panel when the visitor clicks the header
 * bag icon, as in the Framely design. Quantities are changed through the
 * standard eCommerce cart route, so prices, taxes and the header counter stay
 * those of Odoo. The cart page and links opened in a new tab keep their
 * normal behaviour.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { setElementContent } from "@web/core/utils/html";
import { markup } from "@odoo/owl";
import wSaleUtils from "@website_sale/js/website_sale_utils";

export class CartDrawer extends Interaction {
    static selector = "#o_framely_cart_drawer";
    dynamicContent = {
        _document: {
            "t-on-click": this.onDocumentClick,
        },
        _root: {
            "t-on-show.bs.offcanvas": this.loadCart,
        },
        ".o_framely_cartd_content": {
            "t-on-click": this.onContentClick,
        },
        ".o_framely_cartd_count": {
            "t-out": () => (this.cartQuantity ? `(${this.cartQuantity})` : ""),
        },
    };

    setup() {
        this.cartQuantity = 0;
        this.contentEl = this.el.querySelector(".o_framely_cartd_content");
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
            window.location.pathname.startsWith("/shop/cart")
        ) {
            return;
        }
        ev.preventDefault();
        // Close the mobile menu first when the bag sits inside it
        const openMenuEl = linkEl.closest(".offcanvas.show");
        if (openMenuEl) {
            window.Offcanvas.getInstance(openMenuEl)?.hide();
        }
        window.Offcanvas.getOrCreateInstance(this.el).show();
    }

    /**
     * Load the lines and totals of the current cart into the drawer.
     */
    async loadCart() {
        const data = await this.waitFor(rpc("/theme_framely/cart_drawer"));
        this.cartQuantity = data.cart_quantity;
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
        ev.preventDefault();
        this.contentEl.classList.add("o_framely_cartd_busy");
        const data = await this.waitFor(
            rpc("/shop/cart/update", {
                line_id: parseInt(buttonEl.dataset.lineId),
                product_id: parseInt(buttonEl.dataset.productId),
                quantity: Math.max(parseInt(buttonEl.dataset.quantity), 0),
            })
        );
        wSaleUtils.updateCartNavBar(data);
        await this.loadCart();
        this.contentEl.classList.remove("o_framely_cartd_busy");
    }
}

registry.category("public.interactions").add("theme_framely.cart_drawer", CartDrawer);
