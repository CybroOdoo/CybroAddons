/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { rpc } from "@web/core/network/rpc";
import wishlistUtils from "@website_sale/js/wishlist_utils";
import { registry } from "@web/core/registry";

export class ReflectThemeInteractivity extends Interaction {
    static selector = '#wrapwrap';
    dynamicContent = {
        '.pd-acc-trigger': { 't-on-click': this._onAccordionTriggerClick },
        '.thumb-item': { 't-on-click': this._onThumbnailClick },
        '.mobile-menu-btn': { 't-on-click': this._onMobileMenuClick },
        '.reflect-cart-toggle': { 't-on-click': this._onCartToggleClick },
        '.close-cart-sidebar': { 't-on-click': this._onCartCloseClick },
        '#reflect_cart_backdrop': { 't-on-click': this._onCartCloseClick },
        '#cart_sidebar_list': { 't-on-click': this._onCartItemClick },
        '#reflect_add_to_cart, .wishlist-section button[name="add_to_cart"]': {
            't-on-product_added_to_cart': this._onProductAddedToCart,
        },
        // Toolbar attribute filter checkboxes
        '.reflect-attr-check': { 't-on-change': this._onToolbarAttrCheck },
    };

    /**
     * @override
     */
    start() {
        this._initStickyHeader();
        this._initScrollReveal();
        this._initReflectSidebar();
        this._bindReflectSidebarOffcanvas();
        this._initProductAccordions();
        this.addListener(this.el, "click.capture", this._onWishlistAddToCart);
        this.registerCleanup(() => this._unlockPageScrollForCart());

        // Check for ?open_cart=1 to auto-open sidebar (used by checkout "Return to Cart" link)
        const params = new URLSearchParams(window.location.search);
        if (params.get("open_cart") === "1") {
            this._openCartSidebar();
            // Clean up URL without reload
            const newUrl = window.location.pathname + window.location.search.replace(/[?&]open_cart=1(&|$)/, '$1').replace(/[?&]$/, '');
            window.history.replaceState({}, '', newUrl);
        }
    }

    _initReflectSidebar(root = document) {
        root.querySelectorAll('.rs-section-btn').forEach((btn) => {
            if (btn.dataset.rsInit === '1') {
                return;
            }
            btn.dataset.rsInit = '1';
            this.registerCleanup(() => delete btn.dataset.rsInit);

            const targetId = btn.getAttribute('data-rs-target');
            const body = document.getElementById(targetId);
            if (!body) {
                return;
            }

            body.classList.add('rs-open');
            btn.classList.add('rs-open');

            this.addListener(btn, 'click', (ev) => {
                ev.preventDefault();
                const isOpen = body.classList.contains('rs-open');
                body.classList.toggle('rs-open', !isOpen);
                btn.classList.toggle('rs-open', !isOpen);
            });
        });
    }

    _bindReflectSidebarOffcanvas() {
        this.addListener(document, 'shown.bs.offcanvas', (ev) => {
            if (ev.target.id === 'offcanvasFilters') {
                this._initReflectSidebar(ev.target);
            }
        });
    }

    // ─── 1. Accordion Sidebar & Product Accordions ──────────────────────────

    /**
     * On page load: open the first .pd-acc-item that already has .active
     * (set in QWeb template) and set its icon to −.
     * All others stay closed with + icon.
     */
    _initProductAccordions() {
        for (const item of this.el.querySelectorAll(".pd-acc-item")) {
            this._setProductAccordion(item, item.classList.contains("active"));
        }
    }

    _setProductAccordion(item, open) {
        const content = item.querySelector(".pd-acc-content");
        item.classList.toggle("active", open);
        content.style.maxHeight = open ? `${content.scrollHeight}px` : "";
        item.querySelector(".acc-icon").textContent = open ? "−" : "+";
    }

    _onAccordionTriggerClick(ev) {
        const item = ev.currentTarget.closest(".pd-acc-item");
        const wasOpen = item.classList.contains("active");
        for (const accordion of this.el.querySelectorAll(".pd-acc-item")) {
            this._setProductAccordion(accordion, accordion === item && !wasOpen);
        }
    }

    _onThumbnailClick(ev) {
        const thumb = ev.currentTarget;
        const mainImg = this.el.querySelector(".product_detail_img");
        const thumbImg = thumb.querySelector("img");
        if (mainImg && thumbImg) {
            mainImg.style.opacity = "0";
            this.waitForTimeout(() => {
                mainImg.src = thumbImg.src.replace("image_128", "image_1024");
                mainImg.style.opacity = "1";
            }, 200);
            this.el.querySelector(".thumb-item.active")?.classList.remove("active");
            thumb.classList.add("active");
        }
    }

    _initStickyHeader() {
        const header = this.el.querySelector("header");
        if (header) {
            this.addListener(window, "scroll", () => {
                header.classList.toggle("active", window.scrollY > 20);
            });
        }
    }

    _onMobileMenuClick() {
        this.el.querySelector(".mobile-nav")?.classList.toggle("active");
    }

    // ─── 5. Scroll-reveal ───────────────────────────────────────────────────
    _initScrollReveal() {
        const revealEls = this.el.querySelectorAll(".cat-card, .product-card, .story-card, .feature-card");
        if ("IntersectionObserver" in window && revealEls.length) {
            const observer = new IntersectionObserver((entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("reflect-visible");
                        observer.unobserve(entry.target);
                    }
                });
            }, { threshold: 0.1 });
            this.registerCleanup(() => observer.disconnect());
            revealEls.forEach((el) => {
                el.classList.add("reflect-hidden");
                observer.observe(el);
            });
        }
    }

    // ─── 6. Cart Sidebar ────────────────────────────────────────────────────
    _onCartToggleClick(ev) {
        ev.preventDefault();
        ev.stopImmediatePropagation();
        this._openCartSidebar();
    }

    _onCartCloseClick() {
        this.el.querySelectorAll("#reflect_cart_sidebar, #reflect_cart_backdrop")
            .forEach((element) => element.classList.remove("open"));
        this._unlockPageScrollForCart();
    }

    _openCartSidebar() {
        const sidebar = this.el.querySelector("#reflect_cart_sidebar");
        const backdrop = this.el.querySelector("#reflect_cart_backdrop");
        if (!sidebar || !backdrop) {
            return;
        }
        this._lockPageScrollForCart();
        sidebar.classList.add("open");
        backdrop.classList.add("open");
        this._updateCartSidebar();
    }

    _lockPageScrollForCart() {
        if (document.body.classList.contains("reflect-cart-scroll-lock")) {
            return;
        }
        const scrollY = window.scrollY || window.pageYOffset || 0;
        document.body.dataset.reflectCartScrollY = String(scrollY);
        document.body.classList.add("reflect-cart-scroll-lock");
        document.body.style.top = `-${scrollY}px`;
    }

    _unlockPageScrollForCart() {
        if (!document.body.classList.contains("reflect-cart-scroll-lock")) {
            return;
        }
        const scrollY = parseInt(document.body.dataset.reflectCartScrollY || "0", 10);
        document.body.classList.remove("reflect-cart-scroll-lock");
        document.body.style.top = "";
        delete document.body.dataset.reflectCartScrollY;
        window.scrollTo(0, Number.isNaN(scrollY) ? 0 : scrollY);
    }

    async _updateCartSidebar() {
        const listContainer = this.el.querySelector("#cart_sidebar_list");
        const loading = this.el.querySelector("#cart_sidebar_loading");

        if (!listContainer) return;

        loading.classList.remove("d-none");

        try {
            const res = await this.waitFor(fetch("/shop/cart"));
            const html = await this.waitFor(res.text());
            const parser = new DOMParser();
            const doc = parser.parseFromString(html, "text/html");

            const rows = doc.querySelectorAll(".o_cart_product");
            let totalHtml = doc.querySelector("tr[name='o_order_total'] strong.monetary_field")?.innerHTML
                || doc.querySelector(".js_cart_summary #order_total .oe_currency_value")?.parentElement.innerHTML
                || "$0.00";
            let totalQty = 0;

            listContainer.replaceChildren();
            if (!rows.length) {
                listContainer.innerHTML = "<div class='text-center py-5'><p class='text-muted'>Your cart is empty</p><a href='/shop' class='btn btn-dark mt-3'>Start Shopping</a></div>";
            } else {
                rows.forEach(row => {
                    const qtyInput = row.querySelector("input.js_quantity");
                    const id = qtyInput?.getAttribute("data-line-id") || row.getAttribute("data-line-id");
                    if (!id) return;

                    const productTitle = row.querySelector("h6")?.textContent || row.querySelector("strong")?.textContent || "Product";
                    const imgUrl = row.querySelector("img")?.src || "";
                    const qtyValue = qtyInput?.value || 1;
                    const price = row.querySelector("[name='website_sale_cart_line_price'] .oe_currency_value")?.textContent
                        || row.querySelector(".oe_price .oe_currency_value")?.textContent
                        || row.querySelector(".oe_currency_value")?.textContent || "0.00";
                    const symbol = row.querySelector("[name='website_sale_cart_line_price'] .oe_currency_symbol")?.textContent
                        || row.querySelector(".oe_price .oe_currency_symbol")?.textContent
                        || row.querySelector(".oe_currency_symbol")?.textContent || "$";

                    totalQty += parseInt(qtyValue, 10);

                    const itemHtml = `
                        <div class="cart-item-row">
                            <div class="cart-item-img">
                                <img>
                            </div>
                            <div class="cart-item-info">
                                <div class="cart-item-title-row">
                                    <span class="cart-item-title"></span>
                                    <span class="cart-item-price"></span>
                                </div>
                                <div class="cart-item-desc"></div>
                                <div class="cart-item-actions">
                                    <div class="sidebar-qty-selector">
                                        <button class="sidebar-qty-btn minus">-</button>
                                        <input type="text" readonly>
                                        <button class="sidebar-qty-btn plus">+</button>
                                    </div>
                                    <button class="remove-cart-item fw-bold">Remove</button>
                                </div>
                            </div>
                        </div>
                    `;
                    listContainer.insertAdjacentHTML("beforeend", itemHtml);
                    const item = listContainer.lastElementChild;
                    item.dataset.lineId = id;
                    const image = item.querySelector("img");
                    image.src = imgUrl;
                    image.alt = productTitle;
                    item.querySelector(".cart-item-title").textContent = productTitle;
                    item.querySelector(".cart-item-price").textContent = symbol + price;
                    item.querySelector("input").value = qtyValue;
                });
            }

            this.el.querySelector(".sidebar-cart-total").innerHTML = totalHtml;
            this.el.querySelectorAll(".sidebar-cart-count, .o_wsale_cart_quantity")
                .forEach((element) => { element.textContent = totalQty; });

        } catch {
            listContainer.innerHTML = "<p class='text-danger text-center'>Error loading cart</p>";
        } finally {
            loading.classList.add("d-none");
        }
    }

    async _onCartItemClick(ev) {
        const button = ev.target.closest(".sidebar-qty-btn, .remove-cart-item");
        if (!button) {
            return;
        }
        let quantity = 0;
        if (button.classList.contains("sidebar-qty-btn")) {
            const current = parseFloat(button.parentElement.querySelector("input").value) || 1;
            quantity = Math.max(0, current + (button.classList.contains("plus") ? 1 : -1));
        }
        await this._updateCartService(button.closest(".cart-item-row").dataset.lineId, quantity);
    }

    async _updateCartService(lineId, quantity) {
        const params = {
            line_id: parseInt(lineId, 10),
            quantity: quantity
        };

        try {
            await this.waitFor(rpc("/shop/cart/update", params));
            this._updateCartSidebar();
        } catch {
            const listContainer = this.el.querySelector("#cart_sidebar_list");
            if (listContainer) {
                listContainer.innerHTML = "<p class='text-danger text-center'>Error updating cart</p>";
            }
        }
    }

    _onToolbarAttrCheck() {
        const url = new URL(window.location.href);
        const valuesByAttribute = new Map();
        for (const input of this.el.querySelectorAll(".reflect-attr-check")) {
            const attribute = input.dataset.attribId;
            url.searchParams.delete(attribute);
            if (input.checked && attribute && input.dataset.valueId) {
                const values = valuesByAttribute.get(attribute) || [];
                values.push(input.dataset.valueId);
                valuesByAttribute.set(attribute, values);
            }
        }
        url.searchParams.delete("attrib");
        url.searchParams.delete("attribute_values");
        url.searchParams.delete("page");
        for (const [attribute, values] of valuesByAttribute) {
            url.searchParams.set(attribute, values.join(","));
        }
        window.location.href = url.toString();
    }

    async _onWishlistAddToCart(ev) {
        const button = ev.target.closest('.wishlist-section button[name="add_to_cart"]');
        if (!button || button.dataset.productType === "combo") {
            return;
        }
        ev.preventDefault();
        ev.stopImmediatePropagation();
        if (button.disabled) {
            return;
        }
        button.disabled = true;
        try {
            const result = await this.waitFor(rpc("/shop/cart/add", {
                product_template_id: Number(button.dataset.productTemplateId),
                product_id: Number(button.dataset.productId),
                quantity: 1,
            }));
            if (result?.quantity > 0) {
                await this._openCartAfterAdd(button);
            }
        } finally {
            button.disabled = false;
        }
    }

    _onProductAddedToCart(ev) {
        return this._openCartAfterAdd(ev.currentTarget);
    }

    async _openCartAfterAdd(button) {
        const item = button.closest(".o_wishlist_item");
        if (item) {
            await this.waitFor(rpc(`/shop/wishlist/remove/${item.dataset.wishId}`));
            wishlistUtils.removeWishlistProduct(parseInt(item.dataset.productId, 10));
            wishlistUtils.updateWishlistNavBar();
            item.remove();
            wishlistUtils.updateWishlistView();
        }
        this._openCartSidebar();
    }
}

registry.category("public.interactions").add("theme_reflect.ReflectThemeInteractivity", ReflectThemeInteractivity);
