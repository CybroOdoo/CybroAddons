import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

// Keep the supplied Owl Carousel layout and controls without loading a second
// jQuery runtime into Odoo 20's public Interaction framework.
export class KidsCareCarousel extends Interaction {
    static selector = ".section-testimonials .owl-carousel, .section-best-sellers .owl-carousel, .section-skin-care-product .owl-carousel, .section-related-products .owl-carousel, .section-blog .owl-carousel, .thred-carousel, .section-all-the-snekers .owl-carousel";

    start() {
        const originalNodes = Array.from(this.el.childNodes);
        const originalClass = this.el.className;
        const originalStyle = this.el.getAttribute("style");
        const items = Array.from(this.el.children);
        if (!items.length) return;
        const originalItemStyles = items.map(item => item.getAttribute("style"));
        const stage = document.createElement("div");
        stage.className = "owl-stage";
        Object.assign(stage.style, { display: "flex", transition: "transform 0.35s ease" });
        const outer = document.createElement("div");
        outer.className = "owl-stage-outer";
        outer.append(stage);
        stage.append(...items);
        const nav = document.createElement("div");
        nav.className = "owl-nav";
        const previous = document.createElement("button");
        const next = document.createElement("button");
        for (const [button, name, text] of [[previous, "prev", "‹"], [next, "next", "›"]]) {
            button.type = "button";
            button.className = `owl-${name}`;
            button.setAttribute("aria-label", name === "prev" ? "Previous slide" : "Next slide");
            button.textContent = text;
        }
        nav.append(previous, next);
        const dots = document.createElement("div");
        dots.className = "owl-dots";
        this.el.replaceChildren(outer, nav, dots);
        this.el.classList.add("owl-loaded", "owl-drag");
        this.el.style.display = "block";
        let index = 0;
        let visible = items.slice();
        let perView = 1;
        let gap = 10;
        let stride = 0;

        const move = (newIndex) => {
            const maximum = Math.max(0, visible.length - perView);
            if (window.innerWidth < 1000) {
                index = newIndex < 0 ? maximum : newIndex > maximum ? 0 : newIndex;
            } else {
                index = Math.max(0, Math.min(newIndex, maximum));
            }
            stage.style.transform = `translate3d(${-index * stride}px, 0, 0)`;
            previous.disabled = window.innerWidth >= 1000 && index === 0;
            next.disabled = window.innerWidth >= 1000 && index === maximum;
            const activePage = index === maximum ? dots.children.length - 1 : Math.floor(index / perView);
            Array.from(dots.children).forEach((dot, page) => dot.classList.toggle("active", page === activePage));
        };
        const measure = () => {
            const width = window.innerWidth;
            perView = width < 600 ? 1 : width < 1000 ? 2 : this.el.classList.contains("thred-carousel") ? 5 : this.el.closest(".o_wsale_product_page") ? 3 : 2;
            gap = width < 1000 ? 10 : 20;
            const cs = getComputedStyle(this.el);
            const innerWidth = this.el.clientWidth - (parseFloat(cs.paddingLeft) || 0) - (parseFloat(cs.paddingRight) || 0);
            stride = Math.max(0, (innerWidth - gap * (perView - 1)) / perView) + gap;
            stage.style.gap = `${gap}px`;
            visible.forEach(item => {
                item.style.width = `${stride - gap}px`;
                item.style.flex = `0 0 ${stride - gap}px`;
                item.style.minWidth = "0";
            });
            dots.replaceChildren();
            const pages = Math.max(1, Math.ceil(visible.length / perView));
            for (let page = 0; page < pages; page++) {
                const dot = document.createElement("button");
                dot.type = "button";
                dot.className = "owl-dot";
                dot.setAttribute("aria-label", `Go to slide ${page + 1}`);
                dot.append(document.createElement("span"));
                this.addListener(dot, "click", () => move(page * perView));
                dots.append(dot);
            }
            dots.classList.toggle("disabled", visible.length <= perView);
            nav.classList.toggle("disabled", visible.length <= perView || (width >= 600 && width < 1000));
            move(index);
        };
        this.addListener(previous, "click", () => move(index - 1));
        this.addListener(next, "click", () => move(index + 1));
        this.addListener(window, "resize", measure);
        // Best Sellers: the category links above the carousel filter the cards by product category.
        const filterLinks = Array.from(this.el.closest(".section-best-sellers")?.querySelectorAll("[data-kids-filter]") || []);
        const applyFilter = (name) => {
            visible = items.filter(item => !name || item.dataset.kidsCategory === name);
            for (const item of items) {
                item.style.display = visible.includes(item) ? "" : "none";
            }
            filterLinks.forEach(link => link.classList.toggle("active", link.dataset.kidsFilter === name));
            index = 0;
        };
        for (const link of filterLinks) {
            this.addListener(link, "click", (ev) => {
                ev.preventDefault();
                applyFilter(link.dataset.kidsFilter);
                measure();
            });
        }
        if (filterLinks.length) {
            applyFilter((filterLinks.find(link => link.classList.contains("active")) || filterLinks[0]).dataset.kidsFilter);
        }
        measure();
        this.registerCleanup(() => {
            this.el.replaceChildren(...originalNodes);
            this.el.className = originalClass;
            if (originalStyle === null) this.el.removeAttribute("style");
            else this.el.setAttribute("style", originalStyle);
            items.forEach((item, i) => {
                if (originalItemStyles[i] === null) item.removeAttribute("style");
                else item.setAttribute("style", originalItemStyles[i]);
            });
        });
    }
}
registry.category("public.interactions").add("theme_kids_care.carousel", KidsCareCarousel);
