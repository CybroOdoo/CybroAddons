/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.VeloraSiteInteractions = publicWidget.Widget.extend({
    selector: "#wrapwrap",

    events: {
        "click #hamburger": "_onToggleMobileMenu",
        "click #mobileMenuClose": "_onCloseMobileMenu",
        "click #mobileMenuBackdrop": "_onCloseMobileMenu",
        "click #mobileMenu a": "_onCloseMobileMenu",
        "click #backToTop": "_onBackToTop",
    },

    start() {
        this.siteHeader = this.el.querySelector("#siteHeader");
        this.scrollProgress = this.el.querySelector("#scrollProgress");
        this.backToTop = this.el.querySelector("#backToTop");
        this.hamburger = this.el.querySelector("#hamburger");
        this.mobileMenu = this.el.querySelector("#mobileMenu");
        this.mobileMenuBackdrop = this.el.querySelector("#mobileMenuBackdrop");

        this._onScroll = this._updateHeaderOnScroll.bind(this);
        this._onResize = this._checkNavOverflow.bind(this);
        this._onKeydown = this._onKeydown.bind(this);
        // Standalone Velora pages scroll the document, while Odoo's website
        // editor and some frontend routes scroll #wrapwrap. Listen to both.
        window.addEventListener("scroll", this._onScroll, { passive: true });
        document.addEventListener("scroll", this._onScroll, { passive: true });
        this.el.addEventListener("scroll", this._onScroll, { passive: true });
        window.addEventListener("resize", this._onResize, { passive: true });
        document.addEventListener("keydown", this._onKeydown);
        this._updateHeaderOnScroll();
        this._checkNavOverflow();

        return this._super(...arguments);
    },

    destroy() {
        window.removeEventListener("scroll", this._onScroll);
        document.removeEventListener("scroll", this._onScroll);
        this.el.removeEventListener("scroll", this._onScroll);
        window.removeEventListener("resize", this._onResize);
        document.removeEventListener("keydown", this._onKeydown);
        return this._super(...arguments);
    },

    _checkNavOverflow() {
        if (!this.siteHeader) {
            return;
        }
        const navContainer = this.el.querySelector(".nav-container");
        const logo = this.el.querySelector(".logo") || this.el.querySelector(".navbar-brand");
        const navLinks = this.el.querySelector("#navLinks");
        const navActions = this.el.querySelector(".nav-actions");

        if (!navContainer || !logo || !navLinks || !navActions) {
            return;
        }

        const wasDrawerMode = this.siteHeader.classList.contains("header-drawer-mode");
        if (wasDrawerMode) {
            this.siteHeader.classList.remove("header-drawer-mode");
        }

        const logoWidth = logo.offsetWidth || 0;
        const navLinksWidth = navLinks.scrollWidth || 0;
        const navActionsWidth = navActions.offsetWidth || 0;
        const containerWidth = navContainer.clientWidth || 0;

        const totalNeeded = logoWidth + navLinksWidth + navActionsWidth + 50;

        if (totalNeeded > containerWidth && containerWidth > 0) {
            this.siteHeader.classList.add("header-drawer-mode");
        } else if (wasDrawerMode && window.innerWidth > 1150) {
            this.siteHeader.classList.remove("header-drawer-mode");
        }
    },

    _updateHeaderOnScroll() {
        if (!this.siteHeader) {
            return;
        }

        const scrollTop = Math.max(
            window.scrollY,
            document.documentElement.scrollTop,
            document.body.scrollTop,
            this.el.scrollTop,
        );
        const scrollHeight = Math.max(
            document.documentElement.scrollHeight - window.innerHeight,
            this.el.scrollHeight - this.el.clientHeight,
        );
        const progress = scrollHeight > 0 ? (scrollTop / scrollHeight) * 100 : 0;

        if (this.scrollProgress) {
            this.scrollProgress.style.width = `${progress}%`;
        }
        this.siteHeader.classList.toggle("scrolled", scrollTop > 60);
        this.backToTop?.classList.toggle("show", scrollTop > 500);
    },

    _onToggleMobileMenu() {
        if (!this.hamburger || !this.mobileMenu) {
            return;
        }
        const isOpen = this.hamburger.classList.toggle("active");
        this.hamburger.setAttribute("aria-expanded", String(isOpen));
        this.mobileMenu.classList.toggle("active", isOpen);
        this.mobileMenu.setAttribute("aria-hidden", String(!isOpen));
        this.mobileMenuBackdrop?.classList.toggle("active", isOpen);
        document.body.classList.toggle("overflow-hidden", isOpen);
    },

    _onCloseMobileMenu() {
        if (!this.hamburger || !this.mobileMenu) {
            return;
        }
        this.hamburger.classList.remove("active");
        this.hamburger.setAttribute("aria-expanded", "false");
        this.mobileMenu.classList.remove("active");
        this.mobileMenu.setAttribute("aria-hidden", "true");
        this.mobileMenuBackdrop?.classList.remove("active");
        document.body.classList.remove("overflow-hidden");
    },

    _onBackToTop() {
        // Odoo may use #wrapwrap as the scroll container; standard website
        // pages use the browser window. Scrolling both is harmless and keeps
        // the control consistent with the standalone Velora pages.
        this.el.scrollTo({ top: 0, behavior: "smooth" });
        window.scrollTo({ top: 0, behavior: "smooth" });
        document.documentElement.scrollTo({ top: 0, behavior: "smooth" });
    },

    _onKeydown(ev) {
        if (ev.key === "Escape" && this.mobileMenu?.classList.contains("active")) {
            this._onCloseMobileMenu();
        }
    },

});
