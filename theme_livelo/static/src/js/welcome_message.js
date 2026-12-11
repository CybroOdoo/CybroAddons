/** @odoo-module **/

import { WebsiteBuilderAction } from '@website/client_actions/website_preview/website_builder_action';
import { patch } from '@web/core/utils/patch';
import { renderToElement } from '@web/core/utils/render';

patch(WebsiteBuilderAction.prototype, {
    async addWelcomeMessage() {
        if (this.websiteService.isRestrictedEditor && !this.state.isEditing) {
            const wrapEl = this.websiteContent().contentDocument.querySelector('#wrapwrap.homepage #wrap');
            if (wrapEl && !wrapEl.innerHTML.trim()) {
                this.welcomeMessageEl = renderToElement('website.homepage_editor_welcome_message');
                this.welcomeMessageEl.classList.add('o_homepage_editor_welcome_message', 'h-100');
                wrapEl.replaceChildren();
            }
        }
    },
});
