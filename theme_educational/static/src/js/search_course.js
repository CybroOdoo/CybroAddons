import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class SearchCourse extends Interaction {
    static selector = ".o_search_course_snippet";

    dynamicContent = {
        ".o_search_course_btn": { "t-on-click": this.onClickSearch },
        ".o_search_course_input": { "t-on-keydown": this.onKeydown },
    };

    /** Redirect to the shop with the typed search term. */
    redirectToShop() {
        const term = this.el.querySelector(".o_search_course_input").value.trim();
        window.location.assign(`/shop?search=${encodeURIComponent(term)}`);
    }

    onClickSearch(ev) {
        ev.preventDefault();
        this.redirectToShop();
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.redirectToShop();
        }
    }
}

registry.category("public.interactions").add("theme_educational.search_course", SearchCourse);
