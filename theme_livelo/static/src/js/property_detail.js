/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';

export class LiveloPropertyDetail extends Interaction {
    static selector = '#propertyDescriptionContent';

    start() {
        const content = this.el;
        const btn = document.getElementById('btnToggleDescription');
        const icon = document.getElementById('iconToggleDescription');

        if (btn) {
            const fullHeight = content.offsetHeight || content.scrollHeight;
            if (fullHeight > 95) {
                content.classList.add('collapsed-description');
                btn.classList.remove('d-none');

                const onToggle = (e) => {
                    e.preventDefault();
                    if (content.classList.contains('collapsed-description')) {
                        content.classList.remove('collapsed-description');
                        if (btn.childNodes[0]) {
                            btn.childNodes[0].nodeValue = 'View Less ';
                        }
                        if (icon) {
                            icon.className = 'fa fa-chevron-up ms-1';
                        }
                    } else {
                        content.classList.add('collapsed-description');
                        if (btn.childNodes[0]) {
                            btn.childNodes[0].nodeValue = 'View More ';
                        }
                        if (icon) {
                            icon.className = 'fa fa-chevron-down ms-1';
                        }
                    }
                };
                btn.addEventListener('click', onToggle);
                this.registerCleanup(() => btn.removeEventListener('click', onToggle));
            } else {
                content.classList.remove('collapsed-description');
                btn.classList.add('d-none');
            }
        }

        const swiperEl = document.querySelector('.mySwiper-2');
        if (swiperEl && typeof Swiper !== 'undefined' && !document.body.classList.contains('editor_enable')) {
            const swiper = new Swiper('.mySwiper-2', {
                pagination: { el: '.swiper-pagination', clickable: true },
            });
            this.registerCleanup(() => {
                if (swiper && typeof swiper.destroy === 'function') {
                    swiper.destroy(true, true);
                }
            });
        }
    }
}

registry.category('public.interactions').add('theme_livelo.property_detail', LiveloPropertyDetail);
