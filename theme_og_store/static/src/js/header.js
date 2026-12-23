/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.OgStoreHeader = publicWidget.Widget.extend({
    selector: '#header, .navbar',
    events: {
        'click .hamburger, #hamburger': '_onHamburgerClick',
    },

    start() {
        this._super(...arguments);
        $(document).on('click.og_header', (ev) => {
            if (!$(ev.target).closest('#header, .navbar').length) {
                this._closeMenu();
            }
        });
    },

    destroy() {
        $(document).off('click.og_header');
        this._super(...arguments);
    },

    _closeMenu() {
        const $hamburger = this.$('.hamburger, #hamburger');
        const $navLinks = this.$('.nav-links, #myDIV');
        $hamburger.removeClass('active');
        $navLinks.removeClass('active');
    },

    /**
     * @private
     * @param {Event} ev
     */
    _onHamburgerClick(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        const $hamburger = this.$('.hamburger, #hamburger');
        const $navLinks = this.$('.nav-links, #myDIV');
        $hamburger.toggleClass('active');
        $navLinks.toggleClass('active');
    },
});
