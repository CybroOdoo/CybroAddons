/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';

export class StickyHeader extends Interaction {
    static selector = 'header.header-shadow';

    setup() {
        this._onScroll = this._onScroll.bind(this);
        window.addEventListener('scroll', this._onScroll);
        this.registerCleanup(() => window.removeEventListener('scroll', this._onScroll));
    }

    start() {
        this._onScroll();
        this._highlightActiveMenu();
    }

    _onScroll() {
        if (window.scrollY > 50) {
            this.el.classList.add('header-scrolled');
        } else {
            this.el.classList.remove('header-scrolled');
        }
    }

    _highlightActiveMenu() {
        const currentPath = window.location.pathname;
        const navLinks = this.el.querySelectorAll('.navbar-nav .nav-link');
        navLinks.forEach(link => {
            const href = link.getAttribute('href');
            if (!href) {
                return;
            }
            if (href === '/' && currentPath === '/') {
                link.classList.add('active');
            } else if (href !== '/' && currentPath.startsWith(href)) {
                link.classList.add('active');
            } else {
                link.classList.remove('active');
            }
        });
    }
}

registry.category('public.interactions').add('theme_livelo.sticky_header', StickyHeader);
