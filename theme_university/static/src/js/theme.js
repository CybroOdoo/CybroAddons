/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

// HEADER & NAVBAR EFFECT ON SCROLL
publicWidget.registry.UniversityHeader = publicWidget.Widget.extend({
    selector: '#mainNavbar',
    start: function () {
        this._onScroll = this._onScroll.bind(this);
        window.addEventListener('scroll', this._onScroll, { passive: true });
        this._onScroll();
        return this._super.apply(this, arguments);
    },
    destroy: function () {
        window.removeEventListener('scroll', this._onScroll);
        this._super.apply(this, arguments);
    },
    _onScroll: function () {
        if (this.el) {
            this.el.classList.toggle('scrolled', window.scrollY > 60);
        }
    }
});

// BACK TO TOP BUTTON
publicWidget.registry.UniversityBackToTop = publicWidget.Widget.extend({
    selector: '#backToTop',
    events: {
        'click': '_onClick',
    },
    start: function () {
        this._onScroll = this._onScroll.bind(this);
        window.addEventListener('scroll', this._onScroll, { passive: true });
        this._onScroll();
        return this._super.apply(this, arguments);
    },
    destroy: function () {
        window.removeEventListener('scroll', this._onScroll);
        this._super.apply(this, arguments);
    },
    _onScroll: function () {
        if (this.el) {
            this.el.classList.toggle('visible', window.scrollY > 500);
        }
    },
    _onClick: function (e) {
        e.preventDefault();
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
});

// STATS ANIMATED COUNTERS
publicWidget.registry.UniversityCounters = publicWidget.Widget.extend({
    selector: '.stats-section, .hero-stats-row',
    start: function () {
        this.observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    this._animateAll();
                    this.observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.3 });
        this.observer.observe(this.el);
        return this._super.apply(this, arguments);
    },
    destroy: function () {
        if (this.observer) {
            this.observer.disconnect();
        }
        this._super.apply(this, arguments);
    },
    _animateAll: function () {
        const els = this.el.querySelectorAll('.stat-num');
        els.forEach(el => {
            const raw = el.textContent.trim();
            const targetVal = parseInt(raw.replace(/[^0-9]/g, ''));
            const suffix = raw.replace(/[0-9,]/g, '');
            if (isNaN(targetVal)) return;

            const duration = 1600;
            const start = performance.now();

            function step(now) {
                const progress = Math.min((now - start) / duration, 1);
                const eased = 1 - Math.pow(1 - progress, 3);
                const current = Math.floor(eased * targetVal);
                el.textContent = current.toLocaleString() + suffix;
                if (progress < 1) requestAnimationFrame(step);
            }
            requestAnimationFrame(step);
        });
    }
});

// REVEAL ANIMATIONS
publicWidget.registry.UniversityReveal = publicWidget.Widget.extend({
    selector: '.reveal',
    start: function () {
        this.observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('revealed');
                    this.observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.1, rootMargin: '0px 0px -20px 0px' });
        this.observer.observe(this.el);
        return this._super.apply(this, arguments);
    },
    destroy: function () {
        if (this.observer) {
            this.observer.disconnect();
        }
        this._super.apply(this, arguments);
    }
});

// PROGRAM FILTER TABS
publicWidget.registry.UniversityProgramsFilter = publicWidget.Widget.extend({
    selector: '.s_programs_section',
    events: {
        'click .program-filter-tabs .nav-link': '_onTabClick',
    },
    start: function () {
        this.tabs = this.el.querySelectorAll('.program-filter-tabs .nav-link');
        this.grid = this.el.querySelector('.program-grid');
        this.countEl = this.el.querySelector('.program-count');
        this.emptyEl = this.el.querySelector('.program-empty');
        return this._super.apply(this, arguments);
    },
    _onTabClick: function (ev) {
        ev.preventDefault();
        const tab = ev.currentTarget;
        this.tabs.forEach((item) => item.classList.toggle('active', item === tab));
        const filter = tab.dataset.filter || 'all';
        const items = this.grid ? this.grid.querySelectorAll('.program-item') : [];
        let visible = 0;
        items.forEach((item) => {
            const show = filter === 'all' || item.dataset.category === filter;
            item.classList.toggle('hidden', !show);
            item.classList.remove('hiding');
            if (show) visible++;
        });
        if (this.countEl) this.countEl.textContent = visible;
        if (this.emptyEl) this.emptyEl.classList.toggle('d-none', visible > 0);
    },
});
