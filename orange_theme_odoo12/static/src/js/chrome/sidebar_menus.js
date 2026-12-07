/** @odoo-module */
import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { onWillDestroy } from "@odoo/owl";

patch(NavBar.prototype, {
    setup() {
        super.setup();
        this._checkMobileView = this._checkMobileView.bind(this);
        window.addEventListener('resize', this._checkMobileView);
        // Close the sidebar when clicking anywhere outside of it.
        this._onDocumentClick = this._onDocumentClick.bind(this);
        document.addEventListener('click', this._onDocumentClick);
        onWillDestroy(() => {
            window.removeEventListener('resize', this._checkMobileView);
            document.removeEventListener('click', this._onDocumentClick);
        });
    },

    _onDocumentClick(ev) {
        const toggle = document.querySelector('#openSidebar');
        if (!toggle || !toggle.classList.contains('opened')) {
            return; // sidebar is already closed
        }
        // Ignore clicks inside the sidebar or on the hamburger button
        // (the button has its own toggle handler).
        if (ev.target.closest('#sidebar_panel') || ev.target.closest('#openSidebar')) {
            return;
        }
        this._toggleSidebar(false);
    },

    _checkMobileView() {
        const wasMobile = this.state.isMobile;
        this.state.isMobile = window.innerWidth <= 768;

        if (wasMobile !== this.state.isMobile) {
            this._adjustLayoutForDevice();
        }
    },

    _adjustLayoutForDevice() {
        const sidebarPanel = document.querySelector('#sidebar_panel');
        const actionManager = document.querySelector('.o_action_manager');

        if (!sidebarPanel || !actionManager) return;

        if (this.state.isMobile) {
            sidebarPanel.classList.add('mobile-view');
            actionManager.style.marginLeft = '0';
            sidebarPanel.style.display = 'none';
        } else {
            sidebarPanel.classList.remove('mobile-view');
            if (document.querySelector('#openSidebar')?.classList.contains('opened')) {
                actionManager.style.marginLeft = '320px';
            }
        }
    },

    openSidebar(ev) {
        ev.preventDefault();
        const sidebarPanel = document.querySelector('header #sidebar_panel');
        const actionManager = document.querySelector('body .o_action_manager');
        // The "opened" state lives on the toggle button itself (no Font Awesome in Odoo 20).
        const icon = ev.target.closest('#openSidebar');

        const isOpening = !icon.classList.contains('opened');

        if (isOpening) {
            sidebarPanel.style.display = 'block';
            icon.classList.add('opened');
            if (!this.state.isMobile) {
                actionManager.style.marginLeft = '320px';
            }
        } else {
            sidebarPanel.style.display = 'none';
            icon.classList.remove('opened');
            actionManager.style.marginLeft = '0';
        }
    },

    _toggleSidebar(show) {
        const sidebarPanel = document.querySelector('header #sidebar_panel');
        const actionManager = document.querySelector('body .o_action_manager');
        const icon = document.querySelector('#openSidebar');

        if (!sidebarPanel || !actionManager) {
            return;
        }
        if (show) {
            sidebarPanel.style.display = 'block';
            icon?.classList.add('opened');
            if (!this.state.isMobile) {
                actionManager.style.marginLeft = '320px';
            }
        } else {
            sidebarPanel.style.display = 'none';
            icon?.classList.remove('opened');
            actionManager.style.marginLeft = '0';
        }
    }
});