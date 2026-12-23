/** @odoo-module **/
/**
 * Cybrosys Technologies Pvt. Ltd.
 *
 * Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>)
 * Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
 *
 * You can modify it under the terms of the GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
 *
 * This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
 * without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See the GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
 */

/**
 * Public widget for the PowerFit theme: custom cursor, navbar, mobile menu, scroll animations,
 * testimonial carousel, gallery lightbox and the membership prefill on the contact form.
 */

import publicWidget from "@web/legacy/js/public/public_widget";

publicWidget.registry.PowerfitCore = publicWidget.Widget.extend({
    selector: '#wrapwrap',

    start: function () {
        this._initEditableRoot();
        this._initCursor();
        this._initNavbar();
        this._initMobileNav();
        this._initAnimations();
        this._initCarousel();
        this._initLightbox();
        this._initMembershipPrefill();
        return this._super.apply(this, arguments);
    },

    _initEditableRoot: function () {
        const root = this.el;
        // Ensure the main wrap element has the o_editable class on load.
        // This is critical for Odoo's website builder editor to recognize it
        // as an editable root region, allowing drag-and-drop, deletion, and duplication
        // on its child elements without blocking them.
        const wrap = root.querySelector('#wrap');
        if (wrap) {
            wrap.classList.add('o_editable');
        }
    },

    _initCursor: function () {
        const root = this.el;
        const dot = root.querySelector('#cursorDot');
        const ring = root.querySelector('#cursorRing');
        if (!dot || !ring) return;

        let mx = 0, my = 0, rx = 0, ry = 0;
        document.addEventListener('mousemove', (e) => {
            mx = e.clientX;
            my = e.clientY;
            dot.style.left = mx + 'px';
            dot.style.top = my + 'px';
        });

        const animRing = () => {
            rx += (mx - rx) * 0.12;
            ry += (my - ry) * 0.12;
            ring.style.left = rx + 'px';
            ring.style.top = ry + 'px';
            requestAnimationFrame(animRing);
        };
        animRing();

        root.querySelectorAll('a, button, .service-card, .trainer-card, .gallery-item').forEach(el => {
            el.addEventListener('mouseenter', () => { dot.classList.add('hovering'); ring.classList.add('hovering'); });
            el.addEventListener('mouseleave', () => { dot.classList.remove('hovering'); ring.classList.remove('hovering'); });
        });
    },

    _initNavbar: function () {
        const root = this.el;
        const navbar = root.querySelector('#navbar');
        const btt = root.querySelector('#backToTop');

        // Highlight selected navbar menu item matching current page path
        const currentPath = window.location.pathname.replace(/\/$/, '') || '/';
        root.querySelectorAll('.nav-links a, .mobile-nav a').forEach(link => {
            const href = link.getAttribute('href');
            if (href) {
                const linkPath = href.replace(/\/$/, '') || '/';
                if (linkPath === currentPath || (linkPath !== '/' && currentPath.startsWith(linkPath))) {
                    link.classList.add('active');
                } else {
                    link.classList.remove('active');
                }
            }
        });

        // Make Back to Top button functional
        if (btt) {
            btt.addEventListener('click', (e) => {
                e.preventDefault();
                window.scrollTo({ top: 0, behavior: 'smooth' });
            });
        }

        window.addEventListener('scroll', () => {
            if (navbar) {
                if (window.scrollY > 60) {
                    navbar.classList.add('scrolled');
                } else {
                    navbar.classList.remove('scrolled');
                }
            }
            if (btt) {
                if (window.scrollY > 400) {
                    btt.classList.add('visible');
                } else {
                    btt.classList.remove('visible');
                }
            }
        });
    },

    _initMobileNav: function () {
        const root = this.el;
        const hamburger = root.querySelector('#hamburger');
        const mobileNav = root.querySelector('#mobileNav');

        if (hamburger && mobileNav) {
            hamburger.addEventListener('click', () => {
                hamburger.classList.toggle('active');
                mobileNav.classList.toggle('open');
                document.body.style.overflow = mobileNav.classList.contains('open') ? 'hidden' : '';
            });

            mobileNav.querySelectorAll('a').forEach(a => {
                a.addEventListener('click', () => {
                    hamburger.classList.remove('active');
                    mobileNav.classList.remove('open');
                    document.body.style.overflow = '';
                });
            });
        }
    },
    _initAnimations: function () {
        const root = this.el;
        /* ---- Scroll reveal + counters + progress bars ---- */
        const revealObserver = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('visible');
                    revealObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12, rootMargin: '0px 0px -50px 0px' });

        root.querySelectorAll('.reveal').forEach(el => revealObserver.observe(el));

        /* ---- Counter animation ---- */
        function animateCounter(el, target, suffix) {
            let start = 0;
            const duration = 2000;
            const step = (timestamp) => {
                if (!start) start = timestamp;
                const progress = Math.min((timestamp - start) / duration, 1);
                const ease = 1 - Math.pow(1 - progress, 3);
                const val = Math.floor(ease * target);
                el.textContent = val.toLocaleString() + (suffix || '+');
                if (progress < 1) requestAnimationFrame(step);
            };
            requestAnimationFrame(step);
        }

        const counterObserver = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const el = entry.target;
                    const target = parseInt(el.dataset.count);
                    const suffix = el.dataset.suffix || '+';
                    animateCounter(el, target, suffix);
                    counterObserver.unobserve(el);
                }
            });
        }, { threshold: 0.5 });

        root.querySelectorAll('[data-count]').forEach(el => counterObserver.observe(el));

        const progressObserver = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const bar = entry.target;
                    setTimeout(() => { bar.style.width = bar.dataset.width + '%'; }, 200);
                    progressObserver.unobserve(bar);
                }
            });
        }, { threshold: 0.3 });

        root.querySelectorAll('.progress-bar-fill').forEach(el => progressObserver.observe(el));

        /* ---- Quote cascade ---- */
        const quotes = root.querySelectorAll('.quote-item');
        const quoteObserver = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    quotes.forEach((q, i) => setTimeout(() => q.classList.add('visible'), i * 300));
                    quoteObserver.disconnect();
                }
            });
        }, { threshold: 0.2 });

        const quotesContainer = root.querySelector('#quotesContainer');
        if (quotesContainer) quoteObserver.observe(quotesContainer);
    },

    _initCarousel: function () {
        const root = this.el;
        /* ---- Carousel ---- */
        const track = root.querySelector('#testimonialsTrack');
        const dotsWrap = root.querySelector('#carouselDots');
        const cards = track ? track.querySelectorAll('.testimonial-card') : [];
        if (!track || cards.length === 0) return;

        let current = 0;

        function getPerPage() { return window.innerWidth <= 768 ? 1 : 2; }
        function getMaxIndex() { return Math.max(0, cards.length - getPerPage()); }

        function goTo(index) {
            const max = getMaxIndex();
            current = Math.max(0, Math.min(index, max));
            /* Use the actual rendered card width + CSS gap (--sp-4 = 32px) */
            const gap = 32;
            const cardWidth = cards[0] ? cards[0].getBoundingClientRect().width + gap : 0;
            track.style.transform = `translateX(-${current * cardWidth}px)`;
            root.querySelectorAll('.carousel-dot').forEach((d, i) => d.classList.toggle('active', i === current));
        }

        const prevBtn = root.querySelector('#prevBtn');
        const nextBtn = root.querySelector('#nextBtn');
        if (prevBtn) prevBtn.addEventListener('click', () => goTo(current - 1));
        if (nextBtn) nextBtn.addEventListener('click', () => goTo(current + 1));

        if (dotsWrap) {
            dotsWrap.querySelectorAll('.carousel-dot').forEach(d => {
                d.addEventListener('click', () => goTo(parseInt(d.dataset.index)));
            });
        }

        function nextSlide() { goTo(current >= getMaxIndex() ? 0 : current + 1); }
        let autoCarousel = setInterval(nextSlide, 5000);
        track.addEventListener('mouseenter', () => clearInterval(autoCarousel));
        track.addEventListener('mouseleave', () => { autoCarousel = setInterval(nextSlide, 5000); });
        window.addEventListener('resize', () => goTo(0));
    },

    _initLightbox: function () {
        const root = this.el;
        /* ---- Gallery lightbox ---- */
        const lightbox = root.querySelector('#lightbox');
        const lightboxImg = root.querySelector('#lightboxImg');
        if (!lightbox || !lightboxImg) return;

        root.querySelectorAll('.gallery-item img').forEach(img => {
            img.addEventListener('click', () => {
                lightboxImg.src = img.src;
                lightboxImg.alt = img.alt;
                lightbox.classList.add('open');
                document.body.style.overflow = 'hidden';
            });
        });

        const lightboxClose = root.querySelector('#lightboxClose');
        if (lightboxClose) {
            lightboxClose.addEventListener('click', () => {
                lightbox.classList.remove('open');
                document.body.style.overflow = '';
            });
        }

        lightbox.addEventListener('click', e => {
            if (e.target === lightbox) {
                lightbox.classList.remove('open');
                document.body.style.overflow = '';
            }
        });
    },

    _initMembershipPrefill: function () {
        const root = this.el;
        /* ---- Membership plan enquiry prefill ---- *
         * When a visitor clicks "Get Started" on a membership card, they are
         * redirected to /contactus?plan=<tier>&product=<name>&price=<price>.
         */
        const params = new URLSearchParams(window.location.search);
        const plan = params.get('plan');
        const product = params.get('product');
        const price = params.get('price');

        if (!plan) return;   // Not arriving from a membership card — do nothing

        const form = root.querySelector('.s_website_form form');
        if (form) {
            const planDetails = '<br/><br/><span style="font-size: 18px; font-weight: bold;">Gym Plan</span><br/><br/>Selected Gym Plan : ' + plan + (price ? '<br/>Price : $' + price + '/month' : '');

            // We must inject this into the standard 'description' field to avoid Odoo 
            // creating an "Other Information" custom field block which escapes HTML.
            // We use a capturing event listener on the submit button to modify the 
            // description textarea right before Odoo's website form JS reads it.
            const submitBtn = form.querySelector('.s_website_form_send');
            const descField = form.querySelector('textarea[name="description"]');

            if (submitBtn && descField) {
                submitBtn.addEventListener('click', function (e) {
                    // Remove the hidden email_to field to guarantee ZERO custom fields.
                    // If the page is loaded from a cached database view, the XML removal might not have applied.
                    const emailTo = form.querySelector('input[name="email_to"]');
                    if (emailTo) emailTo.remove();

                    // Also remove any other custom fields that might trigger the "Other Information" block
                    form.querySelectorAll('.s_website_form_custom input:not([name="contact_name"]):not([name="phone"])').forEach(el => {
                        if (!['name', 'description', 'email_from', 'phone', 'contact_name'].includes(el.name)) {
                            el.remove();
                        }
                    });

                    if (!descField.value.includes('Selected Gym Plan')) {
                        // Wrap user text in <p> and append the formatted Gym Plan data
                        const userText = descField.value ? '<p>' + descField.value.replace(/\n/g, '<br/>') + '</p>' : '';
                        descField.value = userText + planDetails;
                    }
                }, true); // use capturing phase to run before Odoo's submit handler
            }
        }

        // Also prefill the subject field if it exists, to make it look nice for the user
        // Using a short timeout to ensure it overrides Odoo's session restore if needed
        setTimeout(() => {
            const subjectInput = root.querySelector('#subject') || root.querySelector('input[name="subject"]') || root.querySelector('input[name="name"]');
            if (subjectInput && !subjectInput.value.trim()) {
                subjectInput.value = 'Enquiry for ' + plan + ' Plan';
            }
        }, 300);

        // Scroll the form into view
        setTimeout(() => {
            if (form) form.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }, 500);
    }
});
