/**
 * Framely wishlist actions: "Add all to bag" and "Clear wishlist".
 *
 * Both use the standard eCommerce routes, the same ones the wishlist page
 * calls for a single product: `/shop/cart/add` to add a product to the cart
 * and `/shop/wishlist/remove/<id>` to remove it from the wishlist. As with the
 * "Add to Cart" button of a wishlist card, a product added to the cart leaves
 * the wishlist. Products that cannot be added in one click (combos, products
 * not for sale or sold out) stay in the wishlist.
 */
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { redirect } from "@web/core/utils/urls";
import { Interaction } from "@web/public/interaction";
import wishlistUtils from "@website_sale/js/wishlist_utils";

export class WishlistActions extends Interaction {
    static selector = ".o_wsale_wishlist_page:has(.o_framely_wl_actions)";
    dynamicContent = {
        ".o_framely_wl_add_all": {
            "t-on-click": this.locked(this.onAddAllClick, true),
            "t-att-disabled": () => this.busy,
        },
        ".o_framely_wl_clear": {
            "t-on-click": this.locked(this.onClearClick, true),
            "t-att-disabled": () => this.busy,
        },
    };

    setup() {
        this.busy = false;
    }

    /**
     * Wishlist cards still shown on the page.
     *
     * @returns {HTMLElement[]}
     */
    get items() {
        return [...this.el.querySelectorAll('[name="wishlist_item"]')].filter(
            (item) => item.style.display !== "none"
        );
    }

    /**
     * Remove a wishlist card from the wishlist.
     *
     * @param {HTMLElement} item
     */
    async removeItem(item) {
        await rpc(`/shop/wishlist/remove/${item.dataset.wishId}`);
        wishlistUtils.removeWishlistProduct(parseInt(item.dataset.productId));
        item.style.display = "none";
    }

    /**
     * Add every product that can be bought in one click to the cart, then
     * open the cart.
     */
    async onAddAllClick() {
        this.busy = true;
        let added = 0;
        for (const item of this.items) {
            const button = item.querySelector('button[name="add_to_cart"]');
            if (!button || button.disabled || button.dataset.productType === "combo") {
                continue;
            }
            await this.waitFor(
                rpc("/shop/cart/add", {
                    product_template_id: parseInt(button.dataset.productTemplateId),
                    product_id: parseInt(button.dataset.productId),
                    quantity: 1,
                })
            );
            await this.waitFor(this.removeItem(item));
            added++;
        }
        wishlistUtils.updateWishlistNavBar();
        if (added) {
            redirect("/shop/cart");
        } else {
            this.busy = false;
        }
    }

    /**
     * Remove every product from the wishlist and show the empty state.
     */
    async onClearClick() {
        this.busy = true;
        for (const item of this.items) {
            await this.waitFor(this.removeItem(item));
        }
        wishlistUtils.updateWishlistNavBar();
        redirect("/shop/wishlist");
    }
}

registry
    .category("public.interactions")
    .add("theme_framely.wishlist_actions", WishlistActions);
