/** @odoo-module **/
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { Interaction } from "@web/public/interaction";
import { DivaOwlCarousel, destroyOwlCarousel, initOwlCarousel, loadHtmlInto } from "./utils";

/** Server rendered main product list of the home page. */
export class DivaMainProduct extends Interaction {
    static selector = ".main_product_snippet_class";

    async willStart() {
        await loadHtmlInto(this, "/diva_index_main_product_data");
    }
}

/** Popular products carousel, built from the /popular/products route. */
export class DivaPopularProduct extends Interaction {
    static selector = ".diva_popular_product";

    async willStart() {
        try {
            this.products = await this.waitFor(rpc("/popular/products", {}));
        } catch {
            this.products = [];
        }
    }

    start() {
        const carousel = this.el.querySelector("#owl-theme2");
        if (!carousel) {
            return;
        }
        carousel.replaceChildren();
        carousel.classList.add("owl-carousel", "owl-theme");
        for (const product of this.products) {
            carousel.appendChild(this.buildCard(product));
        }
        const started = initOwlCarousel(carousel, {
            loop: true,
            margin: 30,
            nav: true,
            dots: true,
            smartSpeed: 600,
            autoplay: true,
            autoplayTimeout: 3000,
            responsive: {
                0: { items: 1 },
                768: { items: 2 },
                992: { items: 3 },
            },
        });
        if (started) {
            this.registerCleanup(() => destroyOwlCarousel(carousel));
        }
    }

    buildCard(product) {
        const item = document.createElement("div");
        item.className = "item";
        const card = document.createElement("div");
        card.className = "card";

        const img = document.createElement("img");
        img.className = "card-img-top";
        img.src = product.image_url;
        img.alt = product.name;

        const body = document.createElement("div");
        body.className = "card-body";
        const wrap = document.createElement("div");
        wrap.className = "body_wrapp";
        const title = document.createElement("h5");
        title.className = "card-title";
        title.textContent = product.name;
        const text = document.createElement("p");
        text.className = "card-text";
        wrap.append(title, text);

        const footer = document.createElement("div");
        footer.className = "card-footer d-flex";
        const total = document.createElement("div");
        total.className = "total";
        const count = document.createElement("span");
        count.textContent = `${product.variant_count} ${product.variant_count === 1 ? "Variant" : "Variants"}`;
        total.appendChild(count);
        const link = document.createElement("a");
        link.className = "btn btn-populor";
        link.href = product.url;
        const icon = document.createElement("i");
        icon.className = "oi";
        icon.dataset.icon = "chevron_right";
        link.appendChild(icon);
        footer.append(total, link);

        body.append(wrap, footer);
        card.append(img, body);
        item.appendChild(card);
        return item;
    }
}

/** Shop collection slider rendered by the server. */
export class DivaShopCollection extends Interaction {
    static selector = ".shop_collection_class";

    async willStart() {
        const el = await loadHtmlInto(this, "/shop_collection_data");
        this.loaded = !!el;
    }

    start() {
        const slider = this.el.querySelector("#shop_collection_slider");
        if (slider && initOwlCarousel(slider, {
            loop: true,
            smartSpeed: 450,
            autoplay: true,
            autoplayTimeout: 1000,
            autoplayHoverPause: true,
            dots: true,
            nav: true,
            navText: [
                '<i class="oi oi-filled" data-icon="arrow_circle_left"></i>',
                '<i class="oi oi-filled" data-icon="arrow_circle_right"></i>',
            ],
            animateOut: "fadeOut",
            responsive: {
                0: { items: 1 },
                768: { items: 3 },
            },
        })) {
            this.registerCleanup(() => destroyOwlCarousel(slider));
        }
    }
}

registry.category("public.interactions").add("theme_diva.main_product", DivaMainProduct);
registry.category("public.interactions").add("theme_diva.popular_product", DivaPopularProduct);
registry.category("public.interactions").add("theme_diva.shop_collection", DivaShopCollection);
