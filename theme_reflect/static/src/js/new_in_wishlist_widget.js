/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import wishlistUtils from "@website_sale/js/wishlist_utils";
import { rpc } from "@web/core/network/rpc";

export class ReflectNewInWishlist extends Interaction {
    static selector = '#wrapwrap';
    dynamicContent = {
        '.reflect-newin-wishlist': { 't-on-click': this._onWishlistToggle },
        '.reflect-newin-add-cart': { 't-on-click': this._onAddToCart },
    };

    async _onWishlistToggle(ev) {
        ev.preventDefault();
        const button = ev.currentTarget;
        const productId = parseInt(button.dataset.productProductId, 10);
        if (!productId || button.dataset.processing === '1') {
            return;
        }

        button.dataset.processing = '1';
        const icon = button.querySelector('i.oi');
        const inWishlist = button.classList.contains('o_in_wishlist');

        try {
            if (inWishlist) {
                await this.waitFor(rpc('/shop/new/wishlist/remove', { product_id: productId }));
                wishlistUtils.removeWishlistProduct(productId);
                button.classList.remove('o_in_wishlist');
                if (icon) {
                    icon.classList.remove('oi-filled', 'text-danger');
                }
            } else {
                await this.waitFor(rpc('/shop/wishlist/add', { product_id: productId }));
                wishlistUtils.addWishlistProduct(productId);
                button.classList.add('o_in_wishlist');
                if (icon) {
                    icon.classList.add('oi-filled', 'text-danger');
                }
            }
            wishlistUtils.updateWishlistNavBar();
        } catch {
            // Ignore request errors, leave current state unchanged.
        } finally {
            button.dataset.processing = '0';
        }
    }

    _updateCartQuantity(quantity) {
        const value = `${quantity || 0}`;
        this.el.querySelectorAll('.o_wsale_cart_quantity').forEach((node) => {
            node.textContent = value;
        });
    }

    async _onAddToCart(ev) {
        ev.preventDefault();
        const button = ev.currentTarget;
        const productTemplateId = parseInt(button.dataset.productTemplateId, 10);
        const productId = parseInt(button.dataset.productProductId, 10);
        if (!productTemplateId || !productId || button.dataset.processing === '1') {
            return;
        }

        button.dataset.processing = '1';
        try {
            const data = await this.waitFor(rpc('/shop/cart/add', {
                product_template_id: productTemplateId,
                product_id: productId,
                quantity: 1,
            }));
            this._updateCartQuantity(data?.cart_quantity);
        } catch {
            // Ignore request errors, keep current cart display.
        } finally {
            button.dataset.processing = '0';
        }
    }
}

registry.category("public.interactions").add("theme_reflect.ReflectNewInWishlist", ReflectNewInWishlist);