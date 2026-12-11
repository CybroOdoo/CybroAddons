import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

const SLIDE_SIZE = 3;
let carouselCount = 0;

export function chunkify(items, size = SLIDE_SIZE) {
    const slides = [];
    for (let index = 0; index < items.length; index += size) {
        slides.push({
            index: slides.length,
            active: index === 0,
            items: items.slice(index, index + size),
        });
    }
    return slides;
}

export class TrendingCourses extends Interaction {
    static selector = ".s_top_trending_courses";

    dynamicContent = {
        ".o_trending_placeholder": {
            "t-att-class": () => ({ "d-none": this.slides.length > 0 }),
        },
    };

    setup() {
        this.slides = [];
    }

    async willStart() {
        const { products } = await rpc("/latest_products", {});
        this.slides = chunkify(products);
    }

    start() {
        if (!this.slides.length) {
            return;
        }
        this.renderAt(
            "theme_educational.top_trending_courses_content",
            { slides: this.slides, uniq: ++carouselCount },
            this.el.querySelector(".o_trending_courses_content")
        );
    }
}

registry
    .category("public.interactions")
    .add("theme_educational.trending_courses", TrendingCourses);
