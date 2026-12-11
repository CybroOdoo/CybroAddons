import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { chunkify } from "./trending_courses";

let carouselCount = 0;

export class AwardsStuff extends Interaction {
    static selector = ".s_awards_and_stuff";

    dynamicContent = {
        ".o_awards_placeholder": {
            "t-att-class": () => ({ "d-none": this.slides.length > 0 }),
        },
    };

    setup() {
        this.slides = [];
    }

    async willStart() {
        const { awards } = await rpc("/awards_stuff", {});
        this.slides = chunkify(awards);
    }

    start() {
        if (!this.slides.length) {
            return;
        }
        this.renderAt(
            "theme_educational.awards_and_stuff_content",
            { slides: this.slides, uniq: ++carouselCount },
            this.el.querySelector(".o_awards_content")
        );
    }
}

registry.category("public.interactions").add("theme_educational.awards_stuff", AwardsStuff);
