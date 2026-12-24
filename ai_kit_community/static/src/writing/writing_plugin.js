import { Plugin } from "@html_editor/plugin";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";
import { parseHTML } from "@html_editor/utils/html";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";
import { session } from "@web/session";
import { renderMarkdownToHtml } from "../assistant/markdown";
import { ImageDialog } from "../image/image_dialog";
import { WritingDialog } from "./writing_dialog";

export class AiKitWritingPlugin extends Plugin {
    static id = "aiKitCommunityWriting";
    static dependencies = ["selection", "dom", "history", "dialog"];
    /** @type {import("plugins").EditorResources} */
    resources = {
        user_commands: [
            {
                id: "aiKitCommunityWrite",
                title: _t("Write with AI"),
                description: _t("Draft, improve or translate text with AI Kit"),
                icon: "wand_stars",
                isAvailable: () => Boolean(session.ai_kit_community_enabled),
                run: () => this.openWritingDialog(),
            },
            {
                id: "aiKitCommunityImage",
                title: _t("AI image"),
                description: _t("Create an image from a description with AI Kit"),
                icon: "image",
                isAvailable: () => Boolean(session.ai_kit_community_enabled),
                run: () => this.openImageDialog(),
            },
        ],
        powerbox_categories: withSequence(5, { id: "ai_kit_community", name: _t("AI Kit") }),
        powerbox_items: [
            {
                commandId: "aiKitCommunityWrite",
                categoryId: "ai_kit_community",
                keywords: [_t("ai"), _t("assistant"), _t("rewrite"), _t("translate")],
            },
            {
                commandId: "aiKitCommunityImage",
                categoryId: "ai_kit_community",
                keywords: [_t("ai"), _t("picture"), _t("illustration"), _t("generate")],
            },
        ],
        toolbar_groups: withSequence(55, { id: "ai_kit_community", namespaces: ["compact", "expanded"] }),
        toolbar_items: [
            {
                id: "ai_kit_community_write",
                groupId: "ai_kit_community",
                commandId: "aiKitCommunityWrite",
                description: _t("Improve with AI"),
            },
        ],
    };

    openImageDialog() {
        const cursors = this.dependencies.selection.preserveSelection();
        const recordInfo = this.config.getRecordInfo ? this.config.getRecordInfo() : {};
        return this.dependencies.dialog.addDialog(ImageDialog, {
            resModel: recordInfo.resModel || undefined,
            resId: Number.isInteger(recordInfo.resId) ? recordInfo.resId : undefined,
            onInsert: (image) => {
                cursors.restore();
                const element = this.document.createElement("img");
                element.src = image.src;
                // The marker travels with the picture wherever the text is shown.
                element.alt = image.alt;
                element.title = image.alt;
                element.className = "img-fluid";
                this.dependencies.dom.insert(element);
                this.dependencies.history.commit();
            },
        });
    }

    openWritingDialog() {
        const selectedText = this.document.getSelection()?.toString() || "";
        const cursors = this.dependencies.selection.preserveSelection();
        const recordInfo = this.config.getRecordInfo ? this.config.getRecordInfo() : {};
        return this.dependencies.dialog.addDialog(WritingDialog, {
            selectedText,
            resModel: recordInfo.resModel || undefined,
            resId: Number.isInteger(recordInfo.resId) ? recordInfo.resId : undefined,
            onInsert: (text) => {
                cursors.restore();
                // renderMarkdownToHtml escapes the text and only emits a fixed set of tags.
                this.dependencies.dom.insert(parseHTML(this.document, renderMarkdownToHtml(text)));
                this.dependencies.history.commit();
            },
        });
    }
}

MAIN_PLUGINS.push(AiKitWritingPlugin);
