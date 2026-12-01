/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

const PageBestSellers = publicWidget.Widget.extend({
    selector: ".js_velora_page_bestsellers",

    init() {
        this._super(...arguments);
        this.rpc = this.bindService("rpc");
    },

    async start() {
        await publicWidget.Widget.prototype.start.call(this);
        try {
            this._render(await this.rpc("/velora/page-bestsellers"));
        } catch {
            const message = document.createElement("p");
            message.className = "text-muted text-center";
            message.textContent = "Unable to load best sellers right now.";
            this.el.replaceChildren(message);
        }
    },

    _render(products) {
        const fragment = document.createDocumentFragment();
        for (const product of products || []) {
            const card = document.createElement("article");
            card.className = "product-card reveal in-view";

            card.innerHTML = `
                <div class="product-media">
                    <span class="discount-badge">Bestseller</span>
                    <button class="wishlist-btn" type="button" aria-pressed="false"><i class="fa-regular fa fa-heart"></i></button>
                    <img src="/web/image/product.product/${product.id}/image_512" alt="">
                </div>
                <div class="product-info">
                    <span class="product-brand">Velora Maison</span>
                    <h3 class="product-name"></h3><p class="product-desc"></p>
                    <div class="product-rating"><span aria-hidden="true" style="color:var(--color-gold)">★★★★★</span></div>
                    <div class="product-price-row" style="flex-direction:column;align-items:stretch;gap:1rem;">
                        <div class="price-group" style="text-align:center;margin-bottom:.5rem;"><span class="price-current"></span></div>
                        <button class="btn btn-primary add-cart-btn-text velora-add-cart" type="button" style="padding:.8rem 1rem;font-size:.85rem;">Add to Cart</button>
                    </div>
                </div>`;
            card.querySelector("img").alt = product.name;
            card.querySelector(".wishlist-btn").dataset.id = product.id;
            card.querySelector(".wishlist-btn").setAttribute("aria-label", `Add ${product.name} to wishlist`);
            card.querySelector(".product-name").textContent = product.name;
            card.querySelector(".product-desc").textContent = product.description;
            card.querySelector(".price-current").textContent = product.price_display;
            const cartButton = card.querySelector(".velora-add-cart");
            cartButton.dataset.productId = product.id;
            cartButton.setAttribute("aria-label", `Add ${product.name} to cart`);
            fragment.append(card);
        }
        this.el.replaceChildren(fragment);
    },
});

// Register the widget exactly as the home bestseller block does.  Odoo starts
// registered public widgets on normal page loads; the observer below covers a
// section inserted into an already-open website editor.
publicWidget.registry.VeloraPageBestSeller = PageBestSellers;


export default PageBestSellers;
