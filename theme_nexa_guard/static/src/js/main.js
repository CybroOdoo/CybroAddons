import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/* =========================================================
   NEXA GUARD — SHARED SITE SCRIPTS
   Nav toggle, sticky header, scroll reveal, counters, accordion,
   tabs, back-to-top and FAQ accordion. Loaded on every page.
   ========================================================= */
function initNexaGuardPage() {
    // Avoid attaching the shared listeners more than once.
    if (document.body.dataset.ngSharedInitialized === "true") {
        return;
    }
    document.body.dataset.ngSharedInitialized = "true";

    // Reveal effects are progressive enhancement.
    document.body.classList.add("ng-reveal-animations");

    /* ---- mobile nav toggle ---- */
    const toggle = document.querySelector(".nav-toggle");
    const menu = document.querySelector(".nav-menu");
    const overlay = document.querySelector(".nav-overlay");

    function closeNav() {
        if (toggle) toggle.classList.remove("open");
        if (menu) menu.classList.remove("open");
        if (overlay) overlay.classList.remove("show");
        document.body.style.overflow = "";
        if (toggle) toggle.setAttribute("aria-expanded", "false");
    }

    if (toggle && menu) {
        toggle.addEventListener("click", function () {
            const opening = !menu.classList.contains("open");
            toggle.classList.toggle("open", opening);
            menu.classList.toggle("open", opening);
            if (overlay) overlay.classList.toggle("show", opening);
            document.body.style.overflow = opening ? "hidden" : "";
            toggle.setAttribute("aria-expanded", String(opening));
        });
        if (overlay) overlay.addEventListener("click", closeNav);
    }

    /* ---- mobile dropdown expand on tap ---- */
    document.querySelectorAll(".nav-menu > li").forEach(function (li) {
        const link = li.querySelector(":scope > a");
        const dropdown = li.querySelector(":scope > .dropdown");
        if (dropdown && link) {
            link.addEventListener("click", function (event) {
                if (window.innerWidth <= 1080) {
                    event.preventDefault();
                    li.classList.toggle("open");
                }
            });
        }
    });

    /* ---- sticky header shrink ---- */
    const header = document.querySelector(".site-header");
    if (header) {
        window.addEventListener("scroll", function () {
            header.classList.toggle("shrink", window.scrollY > 40);
        }, { passive: true });
    }

    /* ---- back to top ---- */
    const backTop = document.querySelector(".back-to-top");
    if (backTop) {
        window.addEventListener("scroll", function () {
            backTop.classList.toggle("show", window.scrollY > 500);
        }, { passive: true });
        backTop.addEventListener("click", function () {
            window.scrollTo({ top: 0, behavior: "smooth" });
        });
    }

    /* ---- scroll reveal ---- */
    const revealEls = document.querySelectorAll(".reveal, .reveal-left, .reveal-right, .reveal-scale");
    if ("IntersectionObserver" in window) {
        const revealObserver = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.classList.add("in");
                    revealObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.15, rootMargin: "0px 0px -60px 0px" });
        revealEls.forEach(function (element) { revealObserver.observe(element); });
    } else {
        revealEls.forEach(function (element) { element.classList.add("in"); });
    }

    /* ---- animated counters ---- */
    const counters = document.querySelectorAll("[data-count]");
    if (counters.length && "IntersectionObserver" in window) {
        const counterObserver = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (!entry.isIntersecting) return;
                const element = entry.target;
                const target = parseFloat(element.dataset.count);
                const suffix = element.dataset.suffix || "";
                const duration = 1400;
                const startValue = parseFloat(element.dataset.countStart || "0");
                const start = performance.now();

                function tick(now) {
                    const progress = Math.min((now - start) / duration, 1);
                    const eased = 1 - Math.pow(1 - progress, 3);
                    element.textContent = Math.round(startValue + (target - startValue) * eased) + suffix;
                    if (progress < 1) requestAnimationFrame(tick);
                }

                requestAnimationFrame(tick);
                counterObserver.unobserve(element);
            });
        }, { threshold: 0.4 });
        counters.forEach(function (element) { counterObserver.observe(element); });
    }

    /* ---- animated progress bars / rings ---- */
    const bars = document.querySelectorAll(".progress-bar i");
    const rings = document.querySelectorAll(".ring-stat .ring");
    if ("IntersectionObserver" in window) {
        const barObserver = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.style.width = entry.target.dataset.width || "0%";
                    barObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.4 });
        bars.forEach(function (element) { barObserver.observe(element); });

        const ringObserver = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.style.setProperty("--val", entry.target.dataset.val || 0);
                    ringObserver.unobserve(entry.target);
                }
            });
        }, { threshold: 0.4 });
        rings.forEach(function (element) { ringObserver.observe(element); });
    } else {
        rings.forEach(function (element) {
            element.style.setProperty("--val", element.dataset.val || 0);
        });
        bars.forEach(function (element) {
            element.style.width = element.dataset.width || "0%";
        });
    }

    /* ---- general accordion ---- */
    document.querySelectorAll(".acc-head").forEach(function (head) {
        head.addEventListener("click", function () {
            const item = head.closest(".acc-item");
            const list = item && item.closest(".acc-list");
            if (!item || !list) return;
            const wasActive = item.classList.contains("active");
            list.querySelectorAll(".acc-item").forEach(function (accordionItem) {
                accordionItem.classList.remove("active");
            });
            if (!wasActive) item.classList.add("active");
        });
    });

    /* ---- tabs ---- */
    document.querySelectorAll(".tabs-nav").forEach(function (nav) {
        const localWrapper = nav.closest(".ng-surveillance-tabs");
        const panelsWrap = (localWrapper && localWrapper.querySelector(nav.dataset.target))
            || document.querySelector(nav.dataset.target);

        nav.querySelectorAll(".tab-btn").forEach(function (button) {
            button.addEventListener("click", function () {
                nav.querySelectorAll(".tab-btn").forEach(function (tabButton) {
                    tabButton.classList.remove("active");
                });
                button.classList.add("active");
                if (panelsWrap) {
                    panelsWrap.querySelectorAll(".tab-panel").forEach(function (panel) {
                        panel.classList.remove("active");
                    });
                    const targetPanel = panelsWrap.querySelector("#" + button.dataset.tab);
                    if (targetPanel) targetPanel.classList.add("active");
                }
            });
        });
    });

    /* ---- FAQ accordion ----
       Single-open behavior per FAQ list. Updates aria-expanded and calculates
       each answer's real height so longer answers are not clipped. */
    document.querySelectorAll(".faq-list").forEach(function (list) {
        const items = Array.from(list.querySelectorAll(".faq-item"));

        function closeFaqItem(item) {
            const button = item.querySelector(".faq-q");
            const answer = item.querySelector(".faq-a");
            item.classList.remove("active");
            if (button) button.setAttribute("aria-expanded", "false");
            if (answer) answer.style.maxHeight = "0px";
        }

        function openFaqItem(item) {
            const button = item.querySelector(".faq-q");
            const answer = item.querySelector(".faq-a");
            item.classList.add("active");
            if (button) button.setAttribute("aria-expanded", "true");
            if (answer) answer.style.maxHeight = answer.scrollHeight + "px";
        }

        items.forEach(function (item) {
            const button = item.querySelector(".faq-q");
            const answer = item.querySelector(".faq-a");
            if (!button || !answer) return;

            if (item.classList.contains("active")) {
                openFaqItem(item);
            } else {
                closeFaqItem(item);
            }

            button.addEventListener("click", function () {
                const wasOpen = item.classList.contains("active");
                items.forEach(closeFaqItem);
                if (!wasOpen) openFaqItem(item);
            });
        });

        window.addEventListener("resize", function () {
            const activeItem = list.querySelector(".faq-item.active");
            const activeAnswer = activeItem && activeItem.querySelector(".faq-a");
            if (activeAnswer) activeAnswer.style.maxHeight = activeAnswer.scrollHeight + "px";
        });
    });

}

class NexaGuardInteraction extends Interaction {
    static selector = ".site-header";

    start() {
        initNexaGuardPage();
    }
}

registry.category("public.interactions").add("theme_nexa_guard.main", NexaGuardInteraction);
