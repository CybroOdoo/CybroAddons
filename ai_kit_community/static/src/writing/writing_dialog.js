import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { renderMarkdown } from "../assistant/markdown";

export const TONES = [
    { id: "professional", label: _t("Professional") },
    { id: "friendly", label: _t("Friendly") },
    { id: "persuasive", label: _t("Persuasive") },
    { id: "formal", label: _t("Formal") },
    { id: "casual", label: _t("Casual") },
];

export const LANGUAGES = [
    "English", "French", "Spanish", "German", "Italian", "Portuguese", "Dutch", "Arabic",
    "Hindi", "Chinese", "Japanese", "Korean", "Russian", "Turkish", "Indonesian",
];

export class WritingDialog extends Component {
    static template = "ai_kit_community.WritingDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        onInsert: t.function(),
        selectedText: t.string().optional(""),
        resModel: t.string().optional(),
        resId: t.number().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.tones = TONES;
        this.languages = LANGUAGES;
        this.state = proxy({
            instruction: "",
            tone: TONES[0].id,
            language: LANGUAGES[0],
            result: "",
            error: "",
            isLoading: false,
            lastRequest: null,
        });
    }

    instructionPlaceholder() {
        return this.hasSelection()
            ? _t("e.g. Turn this into a bullet list")
            : _t("e.g. A follow-up email after our product demo");
    }

    hasSelection() {
        return this.props.selectedText.trim().length > 0;
    }

    renderResult() {
        return renderMarkdown(this.state.result);
    }

    /**
     * @param {string} action
     * @param {string} [option]
     */
    async generate(action, option = "") {
        if (this.state.isLoading) {
            return;
        }
        const request = { action, option, instruction: this.state.instruction };
        this.state.lastRequest = request;
        this.state.isLoading = true;
        this.state.error = "";
        try {
            const result = await this.orm.silent.call("ai.kit.engine", "generate_text", [], {
                action,
                option,
                text: this.props.selectedText,
                instruction: request.instruction,
                res_model: this.props.resModel || false,
                res_id: this.props.resId || false,
            });
            this.state.result = result.text;
        } catch (error) {
            this.state.error = error?.data?.message || _t("The assistant could not be reached.");
        } finally {
            this.state.isLoading = false;
        }
    }

    generateFromInstruction() {
        return this.generate(this.hasSelection() ? "custom" : "write");
    }

    retry() {
        const request = this.state.lastRequest;
        if (request) {
            this.state.instruction = request.instruction;
            return this.generate(request.action, request.option);
        }
    }

    onInstructionKeydown(ev) {
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
            ev.preventDefault();
            this.generateFromInstruction();
        }
    }

    insert() {
        this.props.onInsert(this.state.result);
        this.props.close();
    }
}
