/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.VeloraCart = publicWidget.Widget.extend({
    selector: "#wrapwrap",

    events: {
        "click .velora-cart-toggle": "_onOpenDrawer",
        "click #cartClose": "_onCloseDrawer",
        "click #drawerBackdrop": "_onCloseDrawer",
        "click .velora-add-cart": "_onAddToCart",
        "click .remove-cart-item": "_onRemoveFromCart",
        "click #cartDrawer a[href='/shop/checkout']": "_onCheckoutClick",
        "click .wishlist-btn": "_onToggleWishlist",
    },

    /**
     * @override
     */
    init() {
        this._super(...arguments);
        this.rpc = this.bindService("rpc");
    },

    /**
     * @override
     */
    async start() {
        // `publicWidget` restores `_super` once this synchronous call yields,
        // so retain the parent method before awaiting the wishlist request.
        const parentStart = this._super.bind(this);

        this.drawer = this.el.querySelector("#cartDrawer");
        this.backdrop = this.el.querySelector("#drawerBackdrop");
        this._suppressObserver = false;
        this.wishlist = new Map();

        this._watchNativeCartUpdates();
        await this._loadWishlist();
        this._initWishlistState();

        return parentStart(...arguments);
    },

    /**
     * @override
     */
    destroy() {
        this._cartObserver?.disconnect();
        clearTimeout(this._toastTimer);
        return this._super(...arguments);
    },

    // -------------------------------------------------------------------------
    // Event Handlers
    // -------------------------------------------------------------------------

    _onOpenDrawer(ev) {
        ev.preventDefault();
        this._openDrawer();
    },

    _onCloseDrawer() {
        this._closeDrawer();
    },

    _onAddToCart(ev) {
        if (this._isEditorEnabled()) return;

        ev.preventDefault();
        const btn = ev.currentTarget;
        const productId = this._getProductId(btn);
        if (!productId) return;

        this._addToCart(productId, btn);
    },

    _onRemoveFromCart(ev) {
        ev.preventDefault();
        const btn = ev.currentTarget;
        const lineId = parseInt(btn.dataset.lineId, 10);
        const productId = parseInt(btn.dataset.productId, 10);
        if (!lineId || !productId) return;

        this._removeFromCart(lineId, productId);
    },

    _onCheckoutClick(ev) {
        ev.preventDefault();
        window.location.assign(ev.currentTarget.href);
    },

    _onToggleWishlist(ev) {
        if (this._isEditorEnabled()) return;

        const btn = ev.currentTarget;
        const productId = this._getProductId(btn);
        if (!productId) return; // header's icon has no product to add

        ev.preventDefault();
        this._toggleWishlist(productId, btn);
    },

    // -------------------------------------------------------------------------
    // Helpers
    // -------------------------------------------------------------------------

    _isEditorEnabled() {
        return document.body.classList.contains("editor_enable");
    },

    // Odoo updates a hidden input[name="product_id"] inside the product form
    // whenever the customer changes a variant attribute (like Warranty's
    // Duration selector). Prefer that live value over a static data attribute,
    // which only reflects whatever variant was selected at page-load time.
    _getProductId(btn) {
        const form = btn.closest("form");
        const liveInput = form && form.querySelector('input[name="product_id"], .product_id');
        const liveId = liveInput && parseInt(liveInput.value, 10);

        if (liveId) return liveId;

        const staticId = parseInt(btn.dataset.productId || btn.dataset.id, 10);
        return staticId || null;
    },

    // -------------------------------------------------------------------------
    // Wishlist
    // -------------------------------------------------------------------------

    // `wishlist` maps product_id -> wish_id (the product.wishlist record id),
    // since removal needs the record id, not the product id.
    async _loadWishlist() {
        try {
            const items = await this.rpc("/velora/wishlist/ids", {});
            this.wishlist = new Map(items.map((item) => [item.product_id, item.wish_id]));
        } catch (error) {
            // Unable to load wishlist
            this.wishlist = new Map();
        }
    },

    // On page load, mark any rendered wishlist buttons whose product is
    // already saved, so state survives navigation/reload.
    _initWishlistState() {
        this.el.querySelectorAll(".wishlist-btn[data-id]").forEach((btn) => {
            const productId = parseInt(btn.dataset.id, 10);
            if (productId && this.wishlist.has(productId)) {
                btn.classList.add("active");
                btn.setAttribute("aria-pressed", "true");
            }
        });
        this._updateWishlistBadge();
    },

    _toggleWishlist(productId, btn) {
        btn.disabled = true;
        const wasSaved = this.wishlist.has(productId);

        const call = wasSaved
            ? this.rpc("/velora/wishlist/remove", { wish_id: this.wishlist.get(productId) })
            : this.rpc("/shop/wishlist/add", { product_id: productId });

        call
            .then(() => this._syncWishlistButton(productId, btn, !wasSaved))
            .catch(() => {
                this._showToast("Unable to update wishlist. Please try again.");
            })
            .finally(() => {
                btn.disabled = false;
            });
    },

    // Re-fetches from the server (rather than trusting the shape of the
    // add/remove response) so `this.wishlist` always holds accurate wish ids.
    async _syncWishlistButton(productId, btn, added) {
        await this._loadWishlist();

        if (added) {
            btn.classList.add("active");
            btn.setAttribute("aria-pressed", "true");
            this._showToast("Added to wishlist");
        } else {
            btn.classList.remove("active");
            btn.setAttribute("aria-pressed", "false");
            this._showToast("Removed from wishlist");
        }

        this._updateWishlistBadge();
    },

    _updateWishlistBadge() {
        this.el.querySelectorAll(".my_wish_quantity, .my_wishlist_quantity").forEach((badge) => {
            badge.textContent = this.wishlist.size;
        });
    },

    // ============ NATIVE CART SYNC ============

    _watchNativeCartUpdates() {
        const badges = this.el.querySelectorAll(".my_cart_quantity");
        if (!badges.length) return;

        this._cartObserver = new MutationObserver(() => {
            if (this._isEditorEnabled()) return;
            if (this._suppressObserver) return;
            this._reloadDrawer();
        });

        badges.forEach((badge) => {
            this._cartObserver.observe(badge, {
                characterData: true,
                childList: true,
                subtree: true,
            });
        });
    },

    async _addToCart(productId, btn = null) {
        try {
            // Capture the response — Odoo returns cart_quantity (total items)
            // which is the authoritative quantity to show in the badge.
            const result = await this.rpc("/shop/cart/update_json", {
                product_id: productId,
                add_qty: 1,
            });

            await this._reloadDrawer(result?.cart_quantity);

            const productName = btn
                ?.closest(".product-card")
                ?.querySelector(".product-name")
                ?.textContent
                ?.trim();

            this._showToast(productName ? `${productName} added to your bag` : "Added to bag");

            if (btn) {
                this._flashAdded(btn);
            }
        } catch {
            this._showToast("Unable to add item to bag. Please try again.");
        }
    },

    _flashAdded(btn) {
        btn.classList.add("added");
        const icon = btn.querySelector("i");
        const originalClass = icon ? icon.className : null;

        if (icon) {
            icon.className = "fa-solid fa-check";
        }

        setTimeout(() => {
            btn.classList.remove("added");
            if (icon && originalClass) {
                icon.className = originalClass;
            }
        }, 1200);
    },

    _showToast(message) {
        let toast = document.getElementById("veloraCartToast");
        if (!toast) {
            toast = document.createElement("div");
            toast.id = "veloraCartToast";
            toast.className = "velora-cart-toast";
            document.body.appendChild(toast);
        }

        toast.textContent = message;
        toast.classList.add("show");

        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => {
            toast.classList.remove("show");
        }, 1800);
    },

    async _removeFromCart(lineId, productId) {
        try {
            const result = await this.rpc("/shop/cart/update_json", {
                product_id: productId,
                line_id: lineId,
                set_qty: 0,
            });

            await this._reloadDrawer(result?.cart_quantity);
            this._openDrawer();
        } catch {
            this._showToast("Unable to remove item from bag. Please try again.");
        }
    },

    async _reloadDrawer(cartQty) {
        try {
            const html = await fetch("/velora/cart").then((res) => res.text());
            const doc = new DOMParser().parseFromString(html, "text/html");

            const newDrawer = doc.querySelector("#cartDrawer");
            const newBackdrop = doc.querySelector("#drawerBackdrop");

            if (newDrawer && this.drawer) {
                this.drawer.replaceWith(newDrawer);
                this.drawer = this.el.querySelector("#cartDrawer");
            }

            if (newBackdrop && this.backdrop) {
                this.backdrop.replaceWith(newBackdrop);
                this.backdrop = this.el.querySelector("#drawerBackdrop");
            }

            this._updateCartQuantity(cartQty);
        } catch {
            this._updateCartQuantity(cartQty);
        }
    },

    _updateCartQuantity(cartQty) {
        if (!this.drawer) return;
        // Prefer the server-returned total quantity (Odoo's cart_quantity).
        // Fall back to reading data-cart-quantity from #cartDrawer if cartQty is not passed.
        const serverQty = this.drawer.dataset.cartQuantity;
        let fallbackQty = serverQty !== undefined && serverQty !== "" ? parseInt(serverQty, 10) : 0;
        if (isNaN(fallbackQty)) {
            fallbackQty = 0;
        }
        const qty = cartQty ?? fallbackQty;

        this._suppressObserver = true;
        this.el.querySelectorAll(".my_cart_quantity").forEach((badge) => {
            badge.textContent = qty;
            badge.style.display = qty ? "inline-flex" : "none";
        });
        requestAnimationFrame(() => {
            this._suppressObserver = false;
        });
    },

    _openDrawer() {
        if (!this.drawer || !this.backdrop) return;
        this.drawer.classList.add("active");
        this.backdrop.classList.add("active");
        document.body.classList.add("overflow-hidden");
    },

    _closeDrawer() {
        if (!this.drawer || !this.backdrop) return;
        this.drawer.classList.remove("active");
        this.backdrop.classList.remove("active");
        document.body.classList.remove("overflow-hidden");
    },
});

export default publicWidget.registry.VeloraCart;
