import { patch } from "@web/core/utils/patch";
import { createElement } from "@web/core/utils/xml";
import { FormCompiler } from "@web/views/form/form_compiler";
import { FormRenderer } from "@web/views/form/form_renderer";

import { ApprovalStatusPanel } from "./approval_status_panel";

patch(FormRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this.ApprovalStatusPanel = ApprovalStatusPanel;
    },
});

patch(FormCompiler.prototype, {
    /**
     * Place the approval status between the header and the sheet of every form.
     *
     * @override
     */
    compile(key, params = {}) {
        const compiled = super.compile(...arguments);
        const form = compiled.querySelector(".o_form_renderer");
        if (!form || params.isSubView) {
            return compiled;
        }
        const panel = createElement("t", {
            "t-if": "!__comp__.env.inDialog",
            "t-component": "__comp__.ApprovalStatusPanel",
            record: "__comp__.props.record",
        });
        const sheet = form.querySelector(".o_form_sheet_bg > .o_form_sheet");
        const header = form.querySelector(":scope > .o_form_statusbar");
        if (sheet) {
            sheet.before(panel);
        } else if (header) {
            header.after(panel);
        } else {
            form.prepend(panel);
        }
        return compiled;
    },
});
