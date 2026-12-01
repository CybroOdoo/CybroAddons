/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.VeloraBestSeller = publicWidget.Widget.extend({

    selector: ".js_velora_bestsellers",

    init() {
        this._super(...arguments);
        this.rpc = this.bindService("rpc");
    },

    async start() {

        const result = await publicWidget.Widget.prototype.start.call(this);

        try {
            const products = await this.rpc("/velora/bestsellers");
            this.render(products);
        } catch {
            const message = document.createElement("p");
            message.className = "text-muted text-center";
            message.textContent = "Unable to load best sellers right now.";
            this.el.replaceChildren(message);
        }

        return result;
    },

    render(products) {

        this.el.innerHTML = (products || []).map(product => `

            <article class="product-card">

                <div class="product-media">

                    <button class="wishlist-btn"
                            data-id="${product.id}">
                        <i class="fa fa-heart"></i>
                    </button>

                    <img
                        src="/web/image/product.product/${product.id}/image_512"
                        alt="${product.name}">

                </div>

                <div class="product-info">

                    <span class="product-brand">
                        Velora
                    </span>

                    <h3 class="product-name">
                        ${product.name}
                    </h3>

                    <p class="product-desc">
                        ${product.description}
                    </p>

                    <div class="product-rating"
                         aria-label="${Number(product.rating || 5).toFixed(1)} out of 5 stars, ${product.review_count || 0} reviews">
                        <span class="product-stars" aria-hidden="true">★★★★★</span>
                        <span>${Number(product.rating || 5).toFixed(1)} (${product.review_count || 0})</span>
                    </div>

                    <div class="product-price-row">

                        <div class="price-group">

                            <span class="price-current">
                                ${product.price_display}
                            </span>

                        </div>

                        <button
                            class="add-cart-btn velora-add-cart"
                            data-product-id="${product.id}">

                            <i class="fa fa-shopping-bag"></i>

                        </button>

                    </div>

                </div>

            </article>

        `).join("");

    },

});
