/**
 * Nestora wishlist drawer.
 *
 * The header heart opens the saved products in a side panel, as in the Nestora
 * design. Adding and removing use the standard eCommerce routes and the
 * wishlist page stays available from the drawer. A product added to the bag
 * leaves the wishlist, as on the wishlist page.
 */
import { markup } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { setElementContent } from "@web/core/utils/html";
import { Interaction } from "@web/public/interaction";
import { updateCartBadge } from "@theme_nestora_home_decor/js/cart_badge";
import wishlistUtils from "@website_sale_wishlist/js/website_sale_wishlist_utils";

export class NestoraWishlistDrawer extends Interaction {
    static selector = "#o_nestora_wishlist_drawer";
    dynamicContent = {
        _document: {
            "t-on-click": this.onDocumentClick,
        },
        _root: {
            "t-on-show.bs.offcanvas": this.loadWishlist,
        },
        ".o_nestora_drawer_content": {
            "t-on-click": this.locked(this.onContentClick, true),
        },
    };

    setup() {
        this.contentEl = this.el.querySelector(".o_nestora_drawer_content");
    }

    /**
     * Open the drawer instead of going to the wishlist page from the header.
     *
     * @param {MouseEvent} ev
     */
    onDocumentClick(ev) {
        const linkEl = ev.target.closest(".o_wsale_my_wish a[href^='/shop/wishlist']");
        if (
            !linkEl ||
            ev.ctrlKey ||
            ev.metaKey ||
            ev.shiftKey ||
            window.location.pathname.includes("/shop/wishlist")
        ) {
            return;
        }
        ev.preventDefault();
        window.Offcanvas.getOrCreateInstance(this.el).show();
    }

    /**
     * Load the saved products into the drawer.
     */
    async loadWishlist() {
        const data = await this.waitFor(rpc("/theme_nestora_home_decor/wishlist_drawer"));
        setElementContent(this.contentEl, markup(data.html));
    }

    /**
     * Remove a product from the wishlist, as the standard wishlist page does.
     *
     * @param {HTMLElement} itemEl
     */
    async removeItem(itemEl) {
        await this.waitFor(rpc(`/shop/wishlist/remove/${itemEl.dataset.wishId}`));
        wishlistUtils.removeWishlistProduct(parseInt(itemEl.dataset.productId));
        wishlistUtils.updateWishlistNavBar();
    }

    /**
     * Add a saved product to the bag, or remove it from the wishlist.
     *
     * @param {MouseEvent} ev
     */
    async onContentClick(ev) {
        const buttonEl = ev.target.closest(".o_nestora_line_add, .o_nestora_line_remove");
        if (!buttonEl) {
            return;
        }
        const itemEl = buttonEl.closest(".o_nestora_line_item");
        if (buttonEl.classList.contains("o_nestora_line_add")) {
            const data = await this.waitFor(
                rpc("/shop/cart/add", {
                    product_template_id: parseInt(buttonEl.dataset.productTemplateId),
                    product_id: parseInt(itemEl.dataset.productId),
                    quantity: 1,
                })
            );
            updateCartBadge(data.cart_quantity);
        }
        await this.waitFor(this.removeItem(itemEl));
        await this.waitFor(this.loadWishlist());
    }
}

registry
    .category("public.interactions")
    .add("theme_nestora_home_decor.wishlist_drawer", NestoraWishlistDrawer);
