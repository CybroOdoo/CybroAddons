import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export const REVIEW_TAG = "ai_kit_community.extraction_review";
const MAX_FILE_BYTES = 20 * 1024 * 1024;

/**
 * @param {File} file
 * @returns {Promise<string>} the content of the file as base64
 */
export function readAsBase64(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.addEventListener("load", () => resolve(String(reader.result).split(",")[1] || ""));
        reader.addEventListener("error", () => reject(reader.error));
        reader.readAsDataURL(file);
    });
}

/** First step of document reading: say what the document is and hand it over. */
export class ExtractionUpload extends Component {
    static template = "ai_kit_community.ExtractionUpload";

    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ templates: [], templateId: null, models: [], modelId: null, file: null, text: "", error: "", isBusy: false });
        onWillStart(async () => {
            this.state.templates = await this.orm.call("ai.kit.extract.template", "get_for_upload", []);
            this.state.templateId = this.state.templates[0]?.id || null;
            try {
                const choices = await this.orm.call("ai.kit.engine", "get_model_choices", ["extraction"]);
                this.state.models = choices.models;
                this.state.modelId = choices.default_model_id || null;
            } catch {
                this.state.models = [];
            }
        });
    }

    onTemplateChange(ev) {
        this.state.templateId = Number(ev.target.value) || null;
    }

    onModelChange(ev) {
        this.state.modelId = Number(ev.target.value) || null;
    }

    onFileChange(ev) {
        const [file] = ev.target.files;
        this.state.error = file && file.size > MAX_FILE_BYTES ? _t("Files are limited to 20 MB.") : "";
        this.state.file = file && file.size <= MAX_FILE_BYTES ? file : null;
    }

    canRead() {
        return Boolean(this.state.templateId) && !this.state.isBusy && Boolean(this.state.file || this.state.text.trim());
    }

    async read() {
        if (!this.canRead()) {
            return;
        }
        this.state.isBusy = true;
        this.state.error = "";
        try {
            const file = this.state.file;
            const extractionId = await this.orm.call("ai.kit.extraction", "upload", [this.state.templateId], {
                name: file ? file.name : false,
                data: file ? await readAsBase64(file) : false,
                text: file ? false : this.state.text,
                model_id: this.state.modelId || false,
            });
            await this.action.doAction({
                type: "ir.actions.client",
                tag: REVIEW_TAG,
                name: file ? file.name : _t("Pasted text"),
                params: { extraction_id: extractionId },
            });
        } catch (error) {
            this.state.error = error?.data?.message || _t("The document could not be uploaded.");
        } finally {
            this.state.isBusy = false;
        }
    }

}

registry.category("actions").add("ai_kit_community.extraction_upload", ExtractionUpload);
