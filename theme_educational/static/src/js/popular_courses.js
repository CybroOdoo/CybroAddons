import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class PopularCourses extends Interaction {
    static selector = "#popular_courses_section";

    dynamicContent = {
        ".course-tab": { "t-on-click": this.onClickTab },
    };

    /**
     * Highlight the clicked tab and reload the course cards of that tag.
     * @param {MouseEvent} ev
     */
    async onClickTab(ev) {
        ev.preventDefault();
        const tab = ev.currentTarget;
        const tagId = parseInt(tab.dataset.tag) || false;

        for (const other of this.el.querySelectorAll(".course-tab")) {
            other.classList.toggle("active", other === tab);
        }
        const html = await this.waitFor(rpc("/popular_courses/filter", { tag_id: tagId }));
        this.el.querySelector("#course_list").innerHTML = html;
    }
}

registry.category("public.interactions").add("theme_educational.popular_courses", PopularCourses);
