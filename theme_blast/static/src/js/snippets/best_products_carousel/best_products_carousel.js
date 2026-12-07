import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

/** Best Products carousel: loads products, inits Owl Carousel, handles add to cart. */
export class BestProduct extends Interaction {
    static selector = ".best_products_carousel";
    dynamicContent = {
        // Delegated: Owl Carousel clones the cards, so listeners bound to the
        // individual buttons would be missing on the clones.
        _root: { "t-on-click": this.onClick },
    };

    async willStart() {
        this.html = await rpc("/get_product_snippet", {});
    }

    start() {
        if (!this.html) {
            return;
        }
        this.el.innerHTML = this.html;
        const $carousel = window.jQuery(this.el).find("#product");
        $carousel.owlCarousel({
            items: 3,
            loop: true,
            margin: 30,
            stagePadding: 30,
            smartSpeed: 450,
            autoplay: true,
            autoplayTimeout: 5000,
            autoplayHoverPause: true,
            dots: true,
            nav: true,
            navText: [
                '<span class="oi" data-icon="chevron_backward" aria-hidden="true"></span>',
                '<span class="oi" data-icon="chevron_forward" aria-hidden="true"></span>',
            ],
            responsive: {
                0: { items: 1, nav: true },
                600: { items: 2, nav: true },
                1000: { items: 4, nav: true, loop: true },
            },
        });
        this.registerCleanup(() => $carousel.trigger("destroy.owl.carousel"));
    }

    async onClick(ev) {
        const button = ev.target.closest(".btn-add-to-cart");
        if (!button) {
            return;
        }
        ev.preventDefault();
        const { productId, productTemplateId } = button.dataset;
        await this.waitFor(
            this.services.cart.add({
                productTemplateId: parseInt(productTemplateId),
                productId: parseInt(productId),
                quantity: 1,
            })
        );
    }
}

registry.category("public.interactions").add("theme_blast.best_product", BestProduct);
