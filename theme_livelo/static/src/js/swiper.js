/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';

export class LiveloSwiper extends Interaction {
    static selector = '.swiper';

    start() {
        // Ensure Swiper is available before initializing
        if (typeof Swiper === 'undefined') {
            return;
        }

        // SAFEGUARD: Only initialize if this is a real swiper with a wrapper inside!
        if (!this.el.querySelector('.swiper-wrapper')) {
            return;
        }

        const paginationEl = this.el.querySelector('.swiper-pagination');
        const options = {
            slidesPerView: 3,
            spaceBetween: 20,
            grabCursor: true,
            observer: true,
            observeParents: true,
            breakpoints: {
                320: {
                    slidesPerView: 1,
                    spaceBetween: 15,
                },
                576: {
                    slidesPerView: 1.15,
                    spaceBetween: 20,
                },
                768: {
                    slidesPerView: 2,
                    spaceBetween: 25,
                },
                992: {
                    slidesPerView: 3,
                    spaceBetween: 30,
                },
            },
        };

        if (paginationEl) {
            options.pagination = {
                el: paginationEl,
                clickable: true,
            };
        }

        const swiper = new Swiper(this.el, options);
        this.registerCleanup(() => {
            if (swiper && typeof swiper.destroy === 'function') {
                swiper.destroy(true, true);
            }
        });
    }
}

registry.category('public.interactions').add('theme_livelo.swiper', LiveloSwiper);
