import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import wishlistUtils from "@website_sale/js/wishlist_utils";
import { _t } from "@web/core/l10n/translation";

let initialWishlistRequest;
function synchronizeInitialWishlist() {
    if (!initialWishlistRequest) {
        initialWishlistRequest = rpc("/shop/wishlist/get_product_ids").then(ids => {
            wishlistUtils.setWishlistProductIds(ids);
        });
    }
    return initialWishlistRequest;
}
function productId(button) {
    return parseInt(button.closest(".js_product")?.querySelector("[name=add_to_cart]")?.dataset.productId || button.dataset.productProductId);
}
function renderHeart(button, saved) {
    button.classList.toggle("o_in_wishlist", saved);
    button.setAttribute("aria-pressed", String(saved));
    const label = saved ? _t("Remove from wishlist") : _t("Add to wishlist");
    button.title = label;
    button.setAttribute("aria-label", label);
    let icon = button.querySelector(".oi, .fa");
    if (!icon) {
        icon = document.createElement("i");
        icon.className = "oi";
        icon.dataset.icon = "favorite";
        icon.setAttribute("aria-hidden", "true");
        const image = button.querySelector("img");
        if (image) image.replaceWith(icon);
        else button.append(icon);
    }
    icon.classList.toggle("text-danger", saved);
    if (icon.classList.contains("fa")) {
        icon.classList.toggle("fa-heart", saved);
        icon.classList.toggle("fa-heart-o", !saved);
    } else {
        icon.classList.toggle("oi-filled", saved);
    }
}

async function animateWishlistAddition(button) {
    const target = [...document.querySelectorAll(".o_wsale_my_wish")].find(el => el.getClientRects().length);
    const product = button.closest(".oe_product_cart, .item, .js_product, .o_cart_product")
        || document.querySelector("#product_detail_main");
    const image = button.closest("#product_detail_main")?.querySelector(".product-view-img img")
        || product?.querySelector(".item-img img, .kids-care-img img, img:not(.color-code)");
    if (!target || !image || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const from = image.getBoundingClientRect();
    const to = target.getBoundingClientRect();
    if (!from.width || !from.height) return;
    const clone = image.cloneNode();
    clone.removeAttribute("id");
    clone.removeAttribute("class");
    clone.setAttribute("aria-hidden", "true");
    Object.assign(clone.style, {
        position: "fixed", left: `${from.left}px`, top: `${from.top}px`,
        width: `${from.width}px`, height: `${from.height}px`, objectFit: "contain",
        zIndex: "2000", pointerEvents: "none", margin: "0",
    });
    document.body.append(clone);
    try {
        await clone.animate([
            { transform: "translate(0, 0) scale(1)", opacity: 1 },
            { transform: `translate(${to.left + to.width / 2 - from.left - from.width / 2}px, ${to.top + to.height / 2 - from.top - from.height / 2}px) scale(.12)`, opacity: .5 },
        ], { duration: 500, easing: "ease-in-out" }).finished;
    } finally {
        clone.remove();
    }
}
export class WishlistToggle extends Interaction {
    static selector = ".o_add_wishlist_toggle";
    dynamicSelectors = {
        ...this.dynamicSelectors,
        _product: () => this.el.closest(".js_product"),
    };
    dynamicContent = {
        _root: { "t-on-click.prevent": this.locked(this.toggleWishlist, true) },
        _product: { "t-on-product_changed": this.refreshState },
    };
    async willStart() {
        await this.waitFor(synchronizeInitialWishlist());
    }
    start() {
        this.refreshState();
    }
    refreshState() {
        renderHeart(this.el, wishlistUtils.getWishlistProductIds().includes(productId(this.el)));
    }
    async toggleWishlist(ev) {
        const button = ev.currentTarget;
        const id = productId(button);
        if (!id) return;
        const response = await this.waitFor(rpc("/shop/wishlist/toggle", { product_id: id }));
        if (Array.isArray(response.product_ids)) {
            wishlistUtils.setWishlistProductIds(response.product_ids);
        } else if (response.action === "added") {
            wishlistUtils.addWishlistProduct(id);
        } else if (response.action === "removed") {
            wishlistUtils.removeWishlistProduct(id);
        }
        const ids = wishlistUtils.getWishlistProductIds();
        for (const button of document.querySelectorAll(".o_add_wishlist_toggle")) {
            renderHeart(button, ids.includes(productId(button)));
        }
        wishlistUtils.updateWishlistNavBar();
        if (response.action === "added") {
            await this.waitFor(animateWishlistAddition(button));
        }
    }
}
registry.category("public.interactions").add("theme_kids_care.wishlist_toggle", WishlistToggle);
