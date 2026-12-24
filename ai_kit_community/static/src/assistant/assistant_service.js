import { proxy } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { session } from "@web/session";
import { renderMarkdownToHtml } from "./markdown";
import { getRecordContext } from "./record_context";
import { streamChat } from "./stream_client";
import { readAloud, recordAudio, transcribe } from "./voice";

export const OPEN_CLASS = "o_ai_kit_community_open";
const HISTORY_LIMIT = 60;

let activeService = null;

/** Service instance for code that runs outside a component, such as command providers. */
export function getAssistant() {
    return activeService;
}

/** Text of an answer without the Markdown signs a voice should not read. */
export function speakableText(markdown) {
    return (markdown || "")
        .replace(/```[\s\S]*?```/g, " ")
        .replace(/\[(\d+)\]/g, " ")
        .replace(/[*_#`>|]/g, "")
        .replace(/\s+/g, " ")
        .trim();
}

function downloadText(filename, text) {
    const url = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
}

export const assistantService = {
    dependencies: ["orm", "action", "notification", "dialog"],
    start(env, { orm, action: actionService, notification, dialog }) {
        const state = proxy({
            isOpen: false,
            isReady: false,
            config: null,
            view: "chat",
            conversations: [],
            conversationId: null,
            title: "",
            messages: [],
            isStreaming: false,
            draft: "",
            context: null,
            useContext: true,
            modelId: null,
            warning: false,
            prompts: [],
            historySearch: "",
            isDeciding: false,
            collectionId: null,
            assistantId: null,
            file: null,
            imageMode: false,
            isRecording: false,
            isTranscribing: false,
            speakingId: null,
        });
        let recording = null;
        let speech = null;
        let abortController = null;
        let nextLocalId = 1;

        const localId = () => `local-${nextLocalId++}`;

        async function loadConfig() {
            state.config = await orm.call("ai.kit.engine", "get_client_config", []);
            if (!state.modelId) {
                state.modelId = state.config.default_model_id || null;
            }
            state.isReady = true;
        }

        async function refreshContext() {
            const context = getRecordContext(actionService);
            const changed =
                context?.resModel !== state.context?.resModel || context?.resId !== state.context?.resId;
            state.context = context;
            if (changed || !state.prompts.length) {
                state.prompts = await orm.call("ai.kit.prompt", "get_for_panel", [], {
                    usage: "chat",
                    res_model: context?.resModel || false,
                });
            }
        }

        function setOpen(isOpen) {
            state.isOpen = isOpen;
            document.body.classList.toggle(OPEN_CLASS, isOpen);
            if (isOpen) {
                loadConfig();
            }
        }

        /**
         * @param {{ prompt?: string, send?: boolean, newConversation?: boolean, assistantId?: number|null }} [options]
         */
        async function open({ prompt, send, newConversation, assistantId } = {}) {
            setOpen(true);
            state.view = "chat";
            if (!state.isReady) {
                try {
                    await loadConfig();
                } catch {
                    setOpen(false);
                    notification.add(_t("The assistant could not be opened. Try again."), { type: "danger" });
                    return;
                }
            }
            if (state.isStreaming && (newConversation || prompt)) {
                notification.add(_t("Wait for the current answer to finish first."), { type: "info" });
                return;
            }
            await refreshContext();
            if (newConversation) {
                startNewConversation();
            }
            if (assistantId !== undefined && !state.conversationId) {
                state.assistantId = assistantId || null;
            }
            if (prompt) {
                if (send) {
                    await sendMessage(prompt);
                } else {
                    state.draft = prompt;
                }
            }
        }

        function close() {
            // A hidden panel must not keep listening or talking.
            recording?.stop().catch(() => {});
            recording = null;
            speech?.stop();
            speech = null;
            state.isRecording = false;
            state.speakingId = null;
            setOpen(false);
        }

        function toggle() {
            return state.isOpen ? close() : open();
        }

        function startNewConversation() {
            if (state.isStreaming) {
                return;
            }
            state.conversationId = null;
            state.title = "";
            state.messages = [];
            state.warning = false;
            state.view = "chat";
            state.file = null;
        }

        /** What is sent along with a question: the open document or a file, and the knowledge to search. */
        function buildContext() {
            const context = {};
            if (state.file) {
                context.attachment_id = state.file.id;
            } else if (state.useContext && state.context) {
                Object.assign(context, {
                    res_model: state.context.resModel,
                    res_id: state.context.resId,
                    include_thread: true,
                });
            }
            if (state.collectionId) {
                context.collection_ids = [state.collectionId];
            }
            if (state.assistantId) {
                context.assistant_id = state.assistantId;
            }
            return Object.keys(context).length ? context : null;
        }

        function contextLabel() {
            if (state.file) {
                return state.file.name;
            }
            return state.useContext && state.context ? state.context.label : false;
        }

        /**
         * Start a conversation about a file, for example from the attachment viewer.
         *
         * @param {{ id: number, name: string }} file
         * @param {Function} [afterOpen] called once the panel is open, to close the viewer
         */
        async function askAboutFile(file, afterOpen) {
            await open({ newConversation: true });
            state.file = { id: file.id, name: file.name || file.filename || _t("File") };
            afterOpen?.();
        }

        async function generateImage(prompt) {
            state.messages.push({ id: localId(), role: "user", content: prompt, state: "done" });
            state.messages.push({ id: localId(), role: "assistant", content: "", state: "pending", tool_calls: [] });
            const [question, answer] = state.messages.slice(-2);
            state.draft = "";
            state.isStreaming = true;
            try {
                const result = await orm.call("ai.kit.conversation", "generate_image", [
                    state.conversationId ? [state.conversationId] : [],
                    prompt,
                ]);
                state.conversationId = result.conversation_id;
                state.title = result.title;
                Object.assign(question, result.messages[0]);
                Object.assign(answer, result.messages[1]);
            } catch (error) {
                answer.state = "error";
                answer.error = error?.data?.message || _t("The image could not be created.");
            } finally {
                state.isStreaming = false;
            }
        }

        /** Dictation: the first call starts recording, the second one turns it into text. */
        async function toggleRecording() {
            if (state.isTranscribing) {
                return;
            }
            if (!recording) {
                try {
                    recording = await recordAudio();
                    state.isRecording = true;
                } catch {
                    notification.add(_t("The microphone cannot be used. Check the permission in your browser."), {
                        type: "warning",
                    });
                }
                return;
            }
            const current = recording;
            recording = null;
            state.isRecording = false;
            state.isTranscribing = true;
            try {
                const text = await transcribe(await current.stop());
                state.draft = [state.draft.trim(), text].filter(Boolean).join(" ");
            } catch (error) {
                notification.add(error.message || _t("The recording could not be transcribed."), { type: "danger" });
            } finally {
                state.isTranscribing = false;
            }
        }

        async function toggleReadAloud(message) {
            speech?.stop();
            speech = null;
            if (state.speakingId === message.id) {
                state.speakingId = null;
                return;
            }
            state.speakingId = message.id;
            try {
                const started = await readAloud(speakableText(message.content), () => {
                    if (state.speakingId === message.id) {
                        state.speakingId = null;
                    }
                });
                if (state.speakingId !== message.id) {
                    // Another answer was chosen, or the panel closed, while this one was loading.
                    started.stop();
                    return;
                }
                speech = started;
            } catch (error) {
                state.speakingId = null;
                notification.add(error.message || _t("This answer could not be read aloud."), { type: "warning" });
            }
        }

        /** Open what an answer cites: the record, the file or the web page. */
        function openCitation(citation) {
            if (citation.res_model && citation.res_id) {
                return actionService.doAction({
                    type: "ir.actions.act_window",
                    res_model: citation.res_model,
                    res_id: citation.res_id,
                    views: [[false, "form"]],
                    target: "current",
                });
            }
            const url = citation.attachment_id ? `/web/content/${citation.attachment_id}?download=true` : citation.url;
            if (url) {
                window.open(url, "_blank", "noopener");
            }
        }

        async function sendWithoutStream(text, context, assistant, question, resume) {
            if (!state.conversationId) {
                [state.conversationId] = await orm.create("ai.kit.conversation", [
                    state.assistantId ? { assistant_id: state.assistantId } : {},
                ]);
            }
            const result = await orm.call("ai.kit.conversation", "send_message", [[state.conversationId], text], {
                model_id: state.modelId,
                context,
                resume,
            });
            state.title = result.title;
            state.warning = result.warning;
            if (question) {
                Object.assign(question, result.messages[0]);
            }
            Object.assign(assistant, result.messages.at(-1));
            runClientActions(assistant.tool_calls);
        }

        /** Carry out what tools asked the browser to do, such as opening a view. */
        function runClientActions(calls) {
            for (const call of calls || []) {
                if (call.client_action && call.state === "done") {
                    actionService.doAction(call.client_action);
                }
            }
        }

        function mergeCalls(message, calls) {
            for (const call of calls) {
                const index = message.tool_calls.findIndex((item) => item.id === call.id);
                if (index >= 0) {
                    message.tool_calls[index] = call;
                } else {
                    message.tool_calls.push(call);
                }
            }
        }

        async function sendMessage(text, { regenerate = false, resume = false } = {}) {
            text = (text || "").trim();
            if (state.isStreaming || (!text && !regenerate && !resume)) {
                return;
            }
            if (state.imageMode && text && !regenerate && !resume) {
                return generateImage(text);
            }
            await refreshContext();
            const context = buildContext();
            let question = null;
            let resumed = null;
            if (resume) {
                resumed = state.messages.at(-1);
                resumed.state = "pending";
            } else if (regenerate) {
                if (state.messages.at(-1)?.role === "assistant") {
                    state.messages.pop();
                }
            } else {
                state.messages.push({
                    id: localId(),
                    role: "user",
                    content: text,
                    state: "done",
                    context_label: contextLabel(),
                });
                question = state.messages.at(-1);
                state.draft = "";
                // The file travels with the first question; later ones find it in the history.
                state.file = null;
            }
            if (!resumed) {
                state.messages.push({
                    id: localId(),
                    role: "assistant",
                    content: "",
                    state: "pending",
                    error: false,
                    tool_calls: [],
                });
            }
            const assistant = state.messages.at(-1);
            let needsSeparator = Boolean(resumed?.content);
            state.isStreaming = true;
            abortController = new AbortController();
            let started = false;
            let finished = false;
            try {
                await streamChat(
                    {
                        conversation_id: state.conversationId,
                        text,
                        model_id: state.modelId,
                        context,
                        regenerate,
                        resume,
                    },
                    {
                        signal: abortController.signal,
                        onEvent(event) {
                            if (event.type === "start") {
                                started = true;
                                state.conversationId = event.conversation_id;
                                state.title = event.title;
                                state.warning = event.warning;
                                assistant.id = event.assistant_message_id;
                                if (question) {
                                    question.id = event.user_message_id;
                                }
                            } else if (event.type === "delta") {
                                assistant.content += (needsSeparator ? "\n\n" : "") + event.text;
                                needsSeparator = false;
                            } else if (event.type === "tools") {
                                mergeCalls(assistant, event.calls);
                                runClientActions(event.calls);
                            } else if (event.type === "done") {
                                Object.assign(assistant, event.message);
                                finished = true;
                            } else if (event.type === "error") {
                                assistant.state = "error";
                                assistant.error = event.message;
                                finished = true;
                            }
                        },
                    }
                );
                if (!finished) {
                    assistant.state = "error";
                    assistant.error = _t("The connection was interrupted before the answer was complete.");
                }
            } catch (error) {
                if (error.name === "AbortError") {
                    assistant.state = "stopped";
                } else if (!started && !regenerate) {
                    // Streaming is unavailable (for example blocked by a proxy): ask for the full answer.
                    try {
                        await sendWithoutStream(text, context, assistant, question, resume);
                    } catch (fallbackError) {
                        assistant.state = "error";
                        assistant.error =
                            fallbackError?.data?.message || _t("The assistant could not be reached.");
                    }
                } else {
                    assistant.state = "error";
                    assistant.error = _t("The connection was interrupted before the answer was complete.");
                }
            } finally {
                state.isStreaming = false;
                abortController = null;
            }
        }

        function stop() {
            abortController?.abort();
        }

        function regenerate() {
            return sendMessage("", { regenerate: true });
        }

        function pendingCalls(message) {
            return (message.tool_calls || []).filter((call) => call.state === "pending");
        }

        /** Once every action of an answer is decided, let the assistant continue. */
        async function afterDecision(message, calls) {
            mergeCalls(message, calls);
            runClientActions(calls);
            if (!pendingCalls(message).length && message.state === "waiting" && state.messages.at(-1) === message) {
                await sendMessage("", { resume: true });
            }
        }

        async function decide(message, method, callIds, kwargs) {
            if (state.isDeciding || state.isStreaming) {
                return;
            }
            state.isDeciding = true;
            let calls;
            try {
                calls = await orm.call("ai.kit.tool.call", method, [callIds], kwargs);
            } finally {
                state.isDeciding = false;
            }
            await afterDecision(message, calls);
            if (calls.some((call) => ["done", "undone"].includes(call.state) && call.risk !== "read")) {
                // Show the change on the document behind the panel.
                await actionService.doAction({ type: "ir.actions.client", tag: "soft_reload" });
            }
        }

        /**
         * @param {Object} message
         * @param {Object[]} calls calls approved together: they succeed or fail as one plan
         * @param {Object} [edits] values changed on the cards, keyed by call id
         */
        function approveCalls(message, calls, edits = {}) {
            return decide(message, "action_approve", calls.map((call) => call.id), { edits });
        }

        function rejectCalls(message, calls) {
            return decide(message, "action_reject", calls.map((call) => call.id), {});
        }

        function undoCall(message, call) {
            return decide(message, "action_undo", [call.id], {});
        }

        async function setFeedback(message, feedback, reason = "") {
            const value = message.feedback === feedback && !reason ? false : feedback;
            await orm.call("ai.kit.message", "set_feedback", [[message.id], value], { reason });
            message.feedback = value;
        }

        async function usePrompt(prompt, { send = true } = {}) {
            await refreshContext();
            const text = await orm.call("ai.kit.prompt", "render_for_panel", [[prompt.id]], {
                res_model: state.context?.resModel || false,
                res_id: state.context?.resId || false,
            });
            if (send) {
                await sendMessage(text);
            } else {
                state.draft = text;
            }
        }

        const historyRequests = new KeepLast();

        async function loadConversations() {
            const search = state.historySearch.trim();
            // Test runs and the bookkeeping of outside programs are not conversations to come back to.
            const domain = [["origin", "not in", ["test", "mcp", "handoff"]]];
            if (search) {
                domain.push("|", ["name", "ilike", search], ["message_ids.content", "ilike", search]);
            }
            // A slow answer to an earlier search must not replace the answer to a later one.
            state.conversations = await historyRequests.add(
                orm.searchRead("ai.kit.conversation", domain, ["name", "is_pinned", "last_activity"], {
                    limit: HISTORY_LIMIT,
                })
            );
        }

        async function showHistory() {
            state.view = "history";
            await loadConversations();
        }

        async function openConversation(conversationId) {
            if (state.isStreaming) {
                return;
            }
            const [conversation] = await orm.read(
                "ai.kit.conversation",
                [conversationId],
                ["name", "model_id", "assistant_id"]
            );
            state.assistantId = conversation.assistant_id?.id ?? conversation.assistant_id?.[0] ?? null;
            state.messages = await orm.call("ai.kit.conversation", "get_messages", [[conversationId]]);
            state.conversationId = conversationId;
            state.title = conversation.name;
            const modelId = conversation.model_id?.id ?? conversation.model_id?.[0];
            if (modelId && state.config?.models.some((model) => model.id === modelId)) {
                state.modelId = modelId;
            }
            state.warning = false;
            state.view = "chat";
        }

        async function renameConversation(conversationId, name) {
            name = (name || "").trim();
            if (!name) {
                return;
            }
            await orm.write("ai.kit.conversation", [conversationId], { name });
            if (state.conversationId === conversationId) {
                state.title = name;
            }
            await loadConversations();
        }

        async function togglePin(conversation) {
            await orm.write("ai.kit.conversation", [conversation.id], { is_pinned: !conversation.is_pinned });
            await loadConversations();
        }

        function deleteConversation(conversation) {
            dialog.add(ConfirmationDialog, {
                title: _t("Delete conversation"),
                body: _t('"%s" and its messages will be deleted for good.', conversation.name),
                confirmLabel: _t("Delete"),
                confirm: async () => {
                    await orm.unlink("ai.kit.conversation", [conversation.id]);
                    if (state.conversationId === conversation.id) {
                        startNewConversation();
                        state.view = "history";
                    }
                    await loadConversations();
                },
                cancel: () => {},
            });
        }

        async function exportConversation(conversation) {
            const text = await orm.call("ai.kit.conversation", "export_markdown", [[conversation.id]]);
            const filename = `${conversation.name.replace(/[^\p{L}\p{N}]+/gu, "_").slice(0, 60) || "conversation"}.md`;
            downloadText(filename, text);
        }

        async function copyMessage(message) {
            await navigator.clipboard.writeText(message.content);
            notification.add(_t("Copied to the clipboard."), { type: "success" });
        }

        async function postToRecord(message, asNote) {
            await orm.call("ai.kit.message", "action_post_to_record", [[message.id]], {
                body_html: renderMarkdownToHtml(message.content),
                as_note: asNote,
            });
            notification.add(asNote ? _t("Logged as an internal note.") : _t("Message sent."), {
                type: "success",
            });
            await actionService.doAction({ type: "ir.actions.client", tag: "soft_reload" });
        }

        env.bus.addEventListener("ACTION_MANAGER:UI-UPDATED", () => {
            if (state.isOpen) {
                refreshContext();
            }
        });

        activeService = {
            enabled: Boolean(session.ai_kit_community_enabled),
            state,
            open,
            close,
            toggle,
            refreshContext,
            startNewConversation,
            sendMessage,
            stop,
            regenerate,
            pendingCalls,
            approveCalls,
            rejectCalls,
            undoCall,
            setFeedback,
            usePrompt,
            showHistory,
            loadConversations,
            openConversation,
            renameConversation,
            togglePin,
            deleteConversation,
            exportConversation,
            copyMessage,
            postToRecord,
            askAboutFile,
            toggleRecording,
            toggleReadAloud,
            openCitation,
        };
        return activeService;
    },
};

registry.category("services").add("ai_kit_community.assistant", assistantService);
