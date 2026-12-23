/** @odoo-module */

import { renderToElement } from "@web/core/utils/render";
import publicWidget from "@web/legacy/js/public/public_widget";
import { jsonrpc } from "@web/core/network/rpc_service";
import wSaleUtils from "@website_sale/js/website_sale_utils";


publicWidget.registry.bestSeller = publicWidget.Widget.extend({
    selector : '.best_seller_section',

    events: {
        'click .cart-btn': '_onAddToCart',
    },

    async willStart() {
        const result = await jsonrpc('/get_best_sellers', {});
        if(result){
            this.$target.empty().html(renderToElement('theme_og_store.best_seller_data', {result: result}))
        }
    },
    start: async function () {
        this._super(...arguments);
        this._initializeCarousel();
    },

    async _onAddToCart(ev) {
        ev.preventDefault();
        ev.stopPropagation();

        const $button = $(ev.currentTarget);
        const productId = parseInt($button.data('product-id'), 10);
        if (!productId) {
            return;
        }

        try {
            const result = await jsonrpc('/shop/cart/update_json', {
                product_id: productId,
                add_qty: 1,
                display: false,
                force_create: true,
            });
            if (result) {
                if (wSaleUtils) {
                    wSaleUtils.updateCartNavBar(result);
                    if (result.notification_info) {
                        wSaleUtils.showCartNotification(this.call.bind(this), result.notification_info);
                    }
                    const $cart = $('header .o_wsale_my_cart').first();
                    if ($cart.length) {
                        wSaleUtils.animateClone($cart, $button, 25, 40);
                    }
                }
            }
        } catch {
            return;
        }
    },

    _initializeCarousel() {
        const $slider = this.$('#carousel-1');
        if (!$slider.length) return;

        // Initialize Owl Carousel
        $slider.owlCarousel({
            loop: false,
            margin: 20,
            nav: false,
            dots: true,
            mouseDrag: true,
            touchDrag: true,
            responsiveClass: true,
            responsive: {
                0: { items: 2, nav: false, margin: 10 },
                576: { items: 3, nav: false, margin: 14 },
                768: { items: 4, nav: false, margin: 16 },
                1000: { items: 5, nav: false, margin: 20 },
                1200: { items: 6, nav: false, margin: 20 }
            }
        });

        let wheelLock = false;
        $slider.on('wheel', '.owl-stage', (ev) => {
            const orig = ev.originalEvent;
            const delta = Math.abs(orig.deltaX) > Math.abs(orig.deltaY) ? orig.deltaX : orig.deltaY;
            if (!delta) return;

            const owl = $slider.data('owl.carousel');
            if (!owl) return;

            const atStart = owl.current() <= owl.minimum();
            const atEnd = owl.current() >= owl.maximum();
            if ((delta < 0 && atStart) || (delta > 0 && atEnd)) {
                return;
            }

            ev.preventDefault();
            if (wheelLock) return;
            wheelLock = true;
            $slider.trigger(delta > 0 ? 'next.owl.carousel' : 'prev.owl.carousel');
            setTimeout(() => {
                wheelLock = false;
            }, 150);
        });
    },
});
