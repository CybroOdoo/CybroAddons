import { Component, proxy, signal } from "@odoo/owl";
import { formatCurrency } from "@web/core/currency";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { useLayoutEffect } from "@web/owl2/utils";
import { ApprovalCard } from "../approval/approval_card";
import { renderMarkdown } from "./markdown";

const HISTORY_SEARCH_DELAY = 250;

export class AssistantPanel extends Component {
    static template = "ai_kit_community.AssistantPanel";
    static components = { ApprovalCard };

    scrollRef = signal.ref();
    inputRef = signal.ref();

    setup() {
        this.assistant = useService("ai_kit_community.assistant");
        this.actionService = useService("action");
        this.state = this.assistant.state;
        this.local = proxy({ renamingId: null, renameValue: "", feedbackId: null, feedbackReason: "" });
        this.searchHistory = useDebounced(() => this.assistant.loadConversations(), HISTORY_SEARCH_DELAY);
        // Keep the latest text in view while an answer is being written.
        useLayoutEffect(
            () => {
                const element = this.scrollRef();
                if (element) {
                    element.scrollTop = element.scrollHeight;
                }
            },
            () => [
                this.state.isOpen,
                this.state.view,
                this.state.messages.length,
                this.lastContentLength(),
                this.state.messages.at(-1)?.tool_calls?.length,
            ]
        );
        useLayoutEffect(
            () => {
                if (this.state.isOpen && this.state.view === "chat") {
                    this.inputRef()?.focus();
                }
            },
            () => [this.state.isOpen, this.state.view, this.state.conversationId]
        );
    }

    lastContentLength() {
        return this.state.messages.at(-1)?.content.length || 0;
    }

    renderContent(message) {
        return renderMarkdown(message.content);
    }

    lookups(message) {
        return (message.tool_calls || []).filter((call) => call.risk === "read");
    }

    changes(message) {
        return (message.tool_calls || []).filter((call) => call.risk !== "read");
    }

    /** Only answers stored on the server can be rated. */
    canRate(message) {
        return message.state !== "error" && Number.isInteger(message.id);
    }

    isBusy() {
        return this.state.isStreaming || this.state.isDeciding;
    }

    startFeedback(message) {
        this.local.feedbackId = message.id;
        this.local.feedbackReason = "";
    }

    async sendFeedback(message) {
        await this.assistant.setFeedback(message, "down", this.local.feedbackReason);
        this.local.feedbackId = null;
    }

    collections() {
        return this.state.config?.collections || [];
    }

    labels = { noAnswer: _t("The assistant could not answer.") };

    pinLabel(conversation) {
        return conversation.is_pinned ? _t("Unpin") : _t("Pin");
    }

    readAloudLabel(message) {
        return this.state.speakingId === message.id ? _t("Stop reading") : _t("Read aloud");
    }

    micLabel() {
        return this.state.isRecording ? _t("Stop and write down what I said") : _t("Dictate");
    }

    imageModeLabel() {
        return this.state.imageMode ? _t("Back to questions") : _t("Create an image");
    }

    assistants() {
        return this.state.config?.assistants || [];
    }

    /** An assistant is chosen before the first message and stays for the whole conversation. */
    canChooseAssistant() {
        return !this.state.messages.length && !this.state.isStreaming;
    }

    onAssistantChange(ev) {
        this.state.assistantId = Number(ev.target.value) || null;
    }

    onCollectionChange(ev) {
        this.state.collectionId = Number(ev.target.value) || null;
    }

    canDictate() {
        return Boolean(this.state.config?.has_transcription) && Boolean(navigator.mediaDevices);
    }

    /** Answers can always be read aloud: by the configured model, or else by the browser's own voice. */
    canReadAloud() {
        return Boolean(this.state.config?.has_speech) || "speechSynthesis" in window;
    }

    inputPlaceholder() {
        if (this.state.imageMode) {
            return _t("Describe the image to create…");
        }
        if (this.state.isRecording) {
            return _t("Listening… press the microphone again when you are done.");
        }
        return _t("Ask anything, or type / for a saved prompt…");
    }

    canSend() {
        return !this.state.isStreaming && this.state.draft.trim().length > 0 && this.hasModel();
    }

    hasModel() {
        return Boolean(this.state.config?.models.length);
    }

    isBlocked() {
        return Boolean(this.state.config?.disabled) || this.state.config?.budget?.state === "blocked";
    }

    isLast(message) {
        return this.state.messages.at(-1) === message;
    }

    canPost(message) {
        const index = this.state.messages.indexOf(message);
        return this.state.messages.slice(0, index).some((item) => item.role === "user" && item.context_label);
    }

    usageLabel(message) {
        if (!message.tokens) {
            return "";
        }
        const tokens = _t("%s tokens", message.tokens);
        if (!message.cost || !message.currency_id) {
            return tokens;
        }
        return `${tokens} · ${formatCurrency(message.cost, message.currency_id, { digits: [16, 4] })}`;
    }

    matchingCommands() {
        const draft = this.state.draft;
        if (!draft.startsWith("/") || draft.includes(" ") || draft.includes("\n")) {
            return [];
        }
        const typed = draft.slice(1).toLowerCase();
        return this.state.prompts.filter((prompt) => prompt.command && prompt.command.startsWith(typed));
    }

    onInput(ev) {
        this.state.draft = ev.target.value;
    }

    onKeydown(ev) {
        if (ev.key !== "Enter" || ev.shiftKey || ev.isComposing) {
            return;
        }
        ev.preventDefault();
        const [command] = this.matchingCommands();
        if (command) {
            this.assistant.usePrompt(command, { send: false });
        } else if (this.canSend()) {
            this.assistant.sendMessage(this.state.draft);
        }
    }

    onModelChange(ev) {
        this.state.modelId = Number(ev.target.value) || null;
    }

    onHistorySearch(ev) {
        this.state.historySearch = ev.target.value;
        this.searchHistory();
    }

    startRename(conversation) {
        this.local.renamingId = conversation.id;
        this.local.renameValue = conversation.name;
    }

    onRenameInput(ev) {
        this.local.renameValue = ev.target.value;
    }

    async onRenameKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            await this.commitRename();
        } else if (ev.key === "Escape") {
            this.local.renamingId = null;
        }
    }

    async commitRename() {
        const conversationId = this.local.renamingId;
        if (conversationId) {
            this.local.renamingId = null;
            await this.assistant.renameConversation(conversationId, this.local.renameValue);
        }
    }

    openProviders() {
        this.actionService.doAction("ai_kit_community.ai_kit_provider_action");
    }

    openPreferences() {
        this.actionService.doAction("ai_kit_community.ai_kit_user_setting_action_mine");
    }

    openPrompts() {
        this.actionService.doAction("ai_kit_community.ai_kit_prompt_action");
    }
}

registry.category("main_components").add("ai_kit_community.AssistantPanel", {
    Component: AssistantPanel,
});
