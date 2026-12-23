/** @odoo-module **/
/**
 * Powerfit Core Interaction
 *
 * Manages core functionality of the Powerfit theme, including cursor effects,
 * navbar behavior, scroll animations, carousel, lightbox and the membership
 * enquiry prefill. Every element lookup is scoped to the interaction root
 * (`this.el`) and every listener, timer and observer is removed on cleanup.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class PowerfitCore extends Interaction {
    static selector = "#wrapwrap";

    setup() {
        this.isEditor = document.body.classList.contains("editor_enable");
    }

    start() {
        this._initEditableRoot();
        this._initCursor();
        this._initNavbar();
        this._initMobileNav();
        this._initMenuOverflow();
        this._initAnimations();
        this._initCarousel();
        this._initLightbox();
        this._initMembershipPrefill();
    }

    /**
     * Mark #wrap as editable on the public page only. Inside the website
     * builder Odoo manages its own editable roots; adding o_editable after the
     * editor has started leaves orphaned parent references in MovePlugin.
     */
    _initEditableRoot() {
        if (this.isEditor) {
            return;
        }
        const wrap = this.el.querySelector("#wrap");
        if (wrap) {
            wrap.classList.add("o_editable");
        }
    }

    /** Custom cursor: a dot following the pointer and a smoothed ring. */
    _initCursor() {
        const dot = this.el.querySelector("#cursorDot");
        const ring = this.el.querySelector("#cursorRing");
        if (!dot || !ring) {
            return;
        }

        let mx = 0;
        let my = 0;
        let rx = 0;
        let ry = 0;
        this.addListener(document, "mousemove", (ev) => {
            mx = ev.clientX;
            my = ev.clientY;
            dot.style.left = mx + "px";
            dot.style.top = my + "px";
        });

        let frame;
        const animRing = () => {
            rx += (mx - rx) * 0.12;
            ry += (my - ry) * 0.12;
            ring.style.left = rx + "px";
            ring.style.top = ry + "px";
            frame = requestAnimationFrame(animRing);
        };
        animRing();
        this.registerCleanup(() => cancelAnimationFrame(frame));

        const hoverTargets = this.el.querySelectorAll(
            "a, button, .service-card, .trainer-card, .gallery-item"
        );
        this.addListener(hoverTargets, "mouseenter", () => {
            dot.classList.add("hovering");
            ring.classList.add("hovering");
        });
        this.addListener(hoverTargets, "mouseleave", () => {
            dot.classList.remove("hovering");
            ring.classList.remove("hovering");
        });
    }

    /** Navbar: backend bar offset, active link, back-to-top and scroll state. */
    _initNavbar() {
        const navbar = this.el.querySelector("#navbar");
        const btt = this.el.querySelector("#backToTop");

        // When a user is logged in, Odoo renders a backend toolbar
        // (.o_main_navbar) above #wrapwrap. The navbar is position:fixed, so
        // it is pushed down by that bar's height and the hero/banner padding
        // grows by the same amount so content is not hidden beneath it.
        const applyBackendOffset = () => {
            const backendBar = document.body.querySelector(".o_main_navbar");
            const offset = backendBar ? backendBar.offsetHeight : 0;
            if (navbar) {
                navbar.style.top = offset > 0 ? `${offset}px` : "";
            }
            const hero = this.el.querySelector(".hero > .container");
            if (hero) {
                hero.style.paddingTop = offset > 0 ? `${100 + offset}px` : "";
            }
            const banner = this.el.querySelector(".page-banner");
            if (banner) {
                // page-banner already has var(--sp-20) top padding.
                banner.style.paddingTop = offset > 0 ? `calc(var(--sp-20) + ${offset}px)` : "";
            }
        };
        applyBackendOffset();
        this.addListener(window, "resize", applyBackendOffset);

        // Highlight the menu item matching the current page path.
        const currentPath = window.location.pathname.replace(/\/$/, "") || "/";
        for (const link of this.el.querySelectorAll(".nav-links a, .mobile-nav a")) {
            const href = link.getAttribute("href");
            if (!href) {
                continue;
            }
            const linkPath = href.replace(/\/$/, "") || "/";
            const isActive =
                linkPath === currentPath || (linkPath !== "/" && currentPath.startsWith(linkPath));
            link.classList.toggle("active", isActive);
        }

        if (btt) {
            this.addListener(btt, "click", (ev) => {
                ev.preventDefault();
                window.scrollTo({ top: 0, behavior: "smooth" });
            });
        }

        const handleScroll = () => {
            const scrollY = window.scrollY || this.el.scrollTop;
            if (navbar) {
                navbar.classList.toggle("scrolled", scrollY > 60);
            }
            if (btt) {
                btt.classList.toggle("visible", scrollY > 400);
            }
        };
        this.addListener(window, "scroll", handleScroll, { passive: true });
        this.addListener(this.el, "scroll", handleScroll, { passive: true });
    }

    /** Mobile hamburger menu. */
    _initMobileNav() {
        const hamburger = this.el.querySelector("#hamburger");
        const mobileNav = this.el.querySelector("#mobileNav");
        if (!hamburger || !mobileNav) {
            return;
        }

        const close = () => {
            hamburger.classList.remove("active");
            mobileNav.classList.remove("open");
            document.body.style.overflow = "";
        };

        this.addListener(hamburger, "click", () => {
            hamburger.classList.toggle("active");
            mobileNav.classList.toggle("open");
            if (mobileNav.classList.contains("open")) {
                mobileNav.scrollTop = 0;
                document.body.style.overflow = "hidden";
            } else {
                document.body.style.overflow = "";
            }
        });
        this.addListener(mobileNav.querySelectorAll("a"), "click", close);
        this.addListener(window, "resize", () => {
            if (window.innerWidth > 768) {
                close();
            }
        });
    }

    /**
     * Collapse the desktop nav-links into a "+" dropdown when there are too
     * many top-level menu items to fit. Below the mobile breakpoint (768px,
     * matches style.scss) the hamburger owns the full menu, so this is skipped.
     */
    _initMenuOverflow() {
        const navLinks = this.el.querySelector("#navLinks");
        const navbar = this.el.querySelector("#navbar");
        if (!navLinks || !navbar) {
            return;
        }

        const MOBILE_BREAKPOINT = 768; // keep in sync with style.scss
        const MAX_VISIBLE_ITEMS = 6; // show the first 6 links, collapse the rest
        let moreBtn = null; // <li class="menu-more"> toggle, lives inside #navLinks
        let moreDropdown = null; // <ul class="menu-more-dropdown">, lives outside #navLinks

        const restore = () => {
            if (!moreBtn) {
                return;
            }
            for (const li of [...moreDropdown.children]) {
                navLinks.insertBefore(li, moreBtn);
            }
            moreBtn.remove();
            moreDropdown.remove();
            moreBtn = null;
            moreDropdown = null;
        };
        this.registerCleanup(restore);

        // Positioned relative to the navbar rather than nested inside
        // #navLinks, so it cannot be clipped by anything.
        const positionDropdown = () => {
            const navbarRect = navbar.getBoundingClientRect();
            const toggleRect = moreBtn.getBoundingClientRect();
            moreDropdown.style.top = `${toggleRect.bottom - navbarRect.top + 12}px`;
            moreDropdown.style.right = `${navbarRect.right - toggleRect.right}px`;
        };

        const buildMoreButton = () => {
            const li = document.createElement("li");
            li.className = "menu-more";
            li.innerHTML =
                '<a href="#" class="menu-more-toggle" aria-haspopup="true" aria-expanded="false">' +
                '<iconify-icon icon="ph:plus-bold"></iconify-icon></a>';
            navLinks.appendChild(li);

            const dropdown = document.createElement("ul");
            dropdown.className = "menu-more-dropdown";
            navbar.appendChild(dropdown);

            const toggle = li.querySelector(".menu-more-toggle");
            toggle.addEventListener("click", (ev) => {
                ev.preventDefault();
                const isOpen = li.classList.toggle("open");
                toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
                dropdown.classList.toggle("open", isOpen);
                if (isOpen) {
                    positionDropdown();
                }
            });

            moreBtn = li;
            moreDropdown = dropdown;
        };

        const adapt = () => {
            restore();
            // Below the mobile breakpoint the hamburger owns the full menu.
            if (window.matchMedia(`(max-width: ${MOBILE_BREAKPOINT}px)`).matches) {
                return;
            }
            const items = [...navLinks.children];
            if (items.length <= MAX_VISIBLE_ITEMS) {
                return;
            }
            buildMoreButton();
            for (const li of items.slice(MAX_VISIBLE_ITEMS)) {
                moreDropdown.appendChild(li);
            }
        };

        this.addListener(document, "click", (ev) => {
            if (
                moreBtn &&
                moreBtn.classList.contains("open") &&
                !moreBtn.contains(ev.target) &&
                !(moreDropdown && moreDropdown.contains(ev.target))
            ) {
                moreBtn.classList.remove("open");
                moreBtn.querySelector(".menu-more-toggle").setAttribute("aria-expanded", "false");
                moreDropdown.classList.remove("open");
            }
        });
        this.addListener(window, "resize", adapt);
        adapt();
    }

    /** Scroll reveal, counters, progress bars and the quote cascade. */
    _initAnimations() {
        const observe = (entriesCallback, options, elements) => {
            const observer = new IntersectionObserver(entriesCallback, options);
            for (const element of elements) {
                observer.observe(element);
            }
            this.registerCleanup(() => observer.disconnect());
            return observer;
        };

        observe(
            (entries, observer) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("visible");
                        observer.unobserve(entry.target);
                    }
                }
            },
            { threshold: 0.12, rootMargin: "0px 0px -50px 0px" },
            this.el.querySelectorAll(".reveal")
        );

        const animateCounter = (el, target, suffix) => {
            let start = 0;
            const duration = 2000;
            const step = (timestamp) => {
                if (!start) {
                    start = timestamp;
                }
                const progress = Math.min((timestamp - start) / duration, 1);
                const ease = 1 - Math.pow(1 - progress, 3);
                el.textContent = Math.floor(ease * target).toLocaleString() + (suffix || "+");
                if (progress < 1) {
                    requestAnimationFrame(step);
                }
            };
            requestAnimationFrame(step);
        };

        observe(
            (entries, observer) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        const el = entry.target;
                        animateCounter(el, parseInt(el.dataset.count), el.dataset.suffix || "+");
                        observer.unobserve(el);
                    }
                }
            },
            { threshold: 0.5 },
            this.el.querySelectorAll("[data-count]")
        );

        observe(
            (entries, observer) => {
                for (const entry of entries) {
                    if (entry.isIntersecting) {
                        const bar = entry.target;
                        this.waitForTimeout(() => {
                            bar.style.width = bar.dataset.width + "%";
                        }, 200);
                        observer.unobserve(bar);
                    }
                }
            },
            { threshold: 0.3 },
            this.el.querySelectorAll(".progress-bar-fill")
        );

        const quotes = this.el.querySelectorAll(".quote-item");
        const quotesContainer = this.el.querySelector("#quotesContainer");
        if (quotesContainer) {
            observe(
                (entries, observer) => {
                    for (const entry of entries) {
                        if (entry.isIntersecting) {
                            quotes.forEach((quote, index) => {
                                this.waitForTimeout(() => quote.classList.add("visible"), index * 300);
                            });
                            observer.disconnect();
                        }
                    }
                },
                { threshold: 0.2 },
                [quotesContainer]
            );
        }
    }

    /** Testimonials carousel with dots, arrows and autoplay. */
    _initCarousel() {
        const track = this.el.querySelector("#testimonialsTrack");
        const dotsWrap = this.el.querySelector("#carouselDots");
        const cards = track ? track.querySelectorAll(".testimonial-card") : [];
        if (!track || cards.length === 0) {
            return;
        }

        let current = 0;
        const getPerPage = () => (window.innerWidth <= 768 ? 1 : 2);
        const getMaxIndex = () => Math.max(0, cards.length - getPerPage());
        const dots = this.el.querySelectorAll(".carousel-dot");

        // Only show as many dots as there are reachable positions.
        const updateDots = () => {
            const max = getMaxIndex();
            dots.forEach((dot, index) => {
                dot.style.display = index <= max ? "" : "none";
            });
        };

        const goTo = (index) => {
            current = Math.max(0, Math.min(index, getMaxIndex()));
            // Use the actual rendered card width plus the CSS gap (--sp-4 = 32px).
            const gap = 32;
            const cardWidth = cards[0] ? cards[0].getBoundingClientRect().width + gap : 0;
            track.style.transform = `translateX(-${current * cardWidth}px)`;
            dots.forEach((dot, i) => dot.classList.toggle("active", i === current));
            updateDots();
        };

        const prevBtn = this.el.querySelector("#prevBtn");
        const nextBtn = this.el.querySelector("#nextBtn");
        if (prevBtn) {
            this.addListener(prevBtn, "click", () => goTo(current - 1));
        }
        if (nextBtn) {
            this.addListener(nextBtn, "click", () => goTo(current + 1));
        }
        if (dotsWrap) {
            for (const dot of dotsWrap.querySelectorAll(".carousel-dot")) {
                this.addListener(dot, "click", () => goTo(parseInt(dot.dataset.index)));
            }
        }

        const nextSlide = () => goTo(current >= getMaxIndex() ? 0 : current + 1);
        let autoCarousel = setInterval(nextSlide, 5000);
        this.registerCleanup(() => clearInterval(autoCarousel));
        this.addListener(track, "mouseenter", () => clearInterval(autoCarousel));
        this.addListener(track, "mouseleave", () => {
            autoCarousel = setInterval(nextSlide, 5000);
        });
        this.addListener(window, "resize", () => goTo(0));
        updateDots();
    }

    /** Gallery lightbox. */
    _initLightbox() {
        const lightbox = this.el.querySelector("#lightbox");
        const lightboxImg = this.el.querySelector("#lightboxImg");
        if (!lightbox || !lightboxImg) {
            return;
        }

        const close = () => {
            lightbox.classList.remove("open");
            document.body.style.overflow = "";
        };

        for (const img of this.el.querySelectorAll(".gallery-item img")) {
            this.addListener(img, "click", () => {
                lightboxImg.src = img.src;
                lightboxImg.alt = img.alt;
                lightbox.classList.add("open");
                document.body.style.overflow = "hidden";
            });
        }

        const lightboxClose = this.el.querySelector("#lightboxClose");
        if (lightboxClose) {
            this.addListener(lightboxClose, "click", close);
        }
        this.addListener(lightbox, "click", (ev) => {
            if (ev.target === lightbox) {
                close();
            }
        });
    }

    /**
     * Membership plan enquiry prefill. A visitor who clicks "Get Started" on a
     * membership card lands on /contactus?plan=<tier>&product=<name>&price=<price>.
     */
    _initMembershipPrefill() {
        const params = new URLSearchParams(window.location.search);
        const plan = params.get("plan");
        const price = params.get("price");
        if (!plan) {
            return; // Not arriving from a membership card.
        }

        const form = this.el.querySelector(".s_website_form form");
        if (form) {
            // Hidden field rendered in the CRM notes as:
            //   Gym Plan :
            //   Selected Gym Plan : Basic
            //   Price : $20/month
            let planDetails = "\nSelected Gym Plan : " + plan;
            if (price) {
                planDetails += "\nPrice : $" + price + "/month";
            }
            const input = document.createElement("input");
            input.type = "hidden";
            input.name = '<span style="font-size: 18px; font-weight: bold;">Gym Plan</span>';
            input.value = planDetails;
            input.classList.add("s_website_form_input");
            form.appendChild(input);
        }

        // Prefill the subject; the short delay lets it override Odoo's own
        // session restore of the form values.
        this.waitForTimeout(() => {
            const subjectInput = this.el.querySelector("#subject, input[name='subject']");
            if (subjectInput && !subjectInput.value.trim()) {
                subjectInput.value = "Enquiry for " + plan + " Plan";
            }
        }, 300);

        this.waitForTimeout(() => {
            if (form) {
                form.scrollIntoView({ behavior: "smooth", block: "center" });
            }
        }, 500);
    }
}

registry.category("public.interactions").add("theme_powerfit.powerfit_core", PowerfitCore);
