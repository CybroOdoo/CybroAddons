import { Component, markup, useProps } from "@odoo/owl";
import { Wysiwyg } from "@html_editor/wysiwyg";
import { localization } from "@web/core/l10n/localization";
import { isHtmlEmpty } from "@web/core/utils/html";

/**
 * Rich-text input for the freight console (Odoo's own editor: type "/" for
 * lists, tables, headings...). Reports the HTML through onChange, or "" when
 * the text is empty. Give it a t-key per record so it reloads its content.
 */
export class FreightHtmlInput extends Component {
    static template = "freight_management_system.FreightHtmlInput";
    static components = { Wysiwyg };
    props = useProps();

    setup() {
        this.config = {
            content: markup(this.props.value || ""),
            placeholder: this.props.placeholder || "",
            classList: ["o_fc_html_editable"],
            direction: localization.direction || "ltr",
            allowImage: false,
            allowFile: false,
            onChange: () => this.notify(),
            // Standalone editor (no form record): plugins such as the AI
            // ChatGPTPlugin call this on use/destroy, so it must exist.
            getRecordInfo: () => ({
                resModel: undefined,
                resId: undefined,
                data: {},
                fields: {},
                id: undefined,
            }),
        };
    }

    onLoad(editor) {
        this.editor = editor;
    }

    notify() {
        if (!this.editor) {
            return;
        }
        const html = this.editor.getContent();
        this.props.onChange(isHtmlEmpty(html) ? "" : html);
    }
}
