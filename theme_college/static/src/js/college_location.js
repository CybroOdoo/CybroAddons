import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class CollegeLocation extends Interaction {
    static selector = ".college_location_class";

    async willStart() {
        this.html = await rpc("/get_college_locations", {});
    }

    start() {
        if (this.html) {
            const template = document.createElement("template");
            template.innerHTML = this.html;
            this.el.replaceChildren(template.content);
        }
    }
}

registry
    .category("public.interactions")
    .add("theme_college.college_location", CollegeLocation);
