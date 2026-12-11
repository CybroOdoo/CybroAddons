/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';
import { rpc } from '@web/core/network/rpc';

export class LiveloPropertyList extends Interaction {
    static selector = '.s_properties_list';

    setup() {
        let container = this.el.querySelector('.s_properties_list_container');
        if (!container) {
            // Support previously dropped snippet instances without s_properties_list_container
            const oldRow = this.el.querySelector('.container > .row');
            if (oldRow) {
                container = document.createElement('div');
                container.className = 's_properties_list_container o_not_editable';
                container.setAttribute('contenteditable', 'false');
                oldRow.parentNode.insertBefore(container, oldRow);
                oldRow.remove();
            }
        }
        this.container = container;
        if (this.container) {
            this.originalHTML = this.container.innerHTML;
            this.registerCleanup(() => {
                if (this.container && this.originalHTML) {
                    this.container.innerHTML = this.originalHTML;
                }
            });
        }
    }

    async start() {
        if (!this.container) {
            this._setupTabs();
            return;
        }

        try {
            const data = await this.waitFor(rpc('/theme_livelo/get_featured_properties', {}));
            if (data && data.html) {
                this.container.innerHTML = data.html;
            }
        } catch {
            // Keep initial snippet markup if dynamic fetch fails
        }
        this._setupTabs();
    }

    _setupTabs() {
        const instanceId = 'prop_' + Math.random().toString(36).substring(2, 9);
        const navLinks = this.el.querySelectorAll('.s_property_nav_tabs a, .nav-tabs a[data-bs-toggle="tab"]');
        const panes = this.el.querySelectorAll('.s_property_tab_content > .tab-pane, .tab-content > .tab-pane');

        if (!navLinks.length || !panes.length) {
            return;
        }

        // Assign unique IDs to panes and link nav items by index
        panes.forEach((pane, idx) => {
            const newId = `${instanceId}_tab_${idx}`;
            pane.setAttribute('id', newId);
        });

        navLinks.forEach((link, idx) => {
            const targetPane = panes[idx];
            if (targetPane) {
                const newTarget = '#' + targetPane.getAttribute('id');
                link.setAttribute('href', newTarget);
                link.setAttribute('data-bs-target', newTarget);
            }
            // Remove data-bs-toggle to prevent Bootstrap Tab plugin from
            // conflicting with our manual click handler
            link.removeAttribute('data-bs-toggle');
            const onClick = (e) => {
                e.preventDefault();
                navLinks.forEach(l => l.classList.remove('active'));
                link.classList.add('active');
                panes.forEach(p => p.classList.remove('show', 'active'));
                if (targetPane) {
                    targetPane.classList.add('show', 'active');
                }
            };
            link.addEventListener('click', onClick);
            this.registerCleanup(() => link.removeEventListener('click', onClick));
        });
    }
}

registry.category('public.interactions').add('theme_livelo.property_list', LiveloPropertyList);
