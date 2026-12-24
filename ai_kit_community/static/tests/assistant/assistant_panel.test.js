import { expect, test } from "@odoo/hoot";
import { click, edit, press, queryAllTexts, select } from "@odoo/hoot-dom";
import { advanceTime, animationFrame } from "@odoo/hoot-mock";
import {
    getService,
    mountWithCleanup,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { browser } from "@web/core/browser/browser";
import { STREAM_URL } from "@ai_kit_community/assistant/stream_client";
import { AssistantPanel } from "@ai_kit_community/assistant/assistant_panel";
import { streamResponse } from "./stream_helpers";

defineMailModels();

const CONFIG = {
    enabled: true,
    disabled: false,
    is_manager: true,
    is_admin: true,
    models: [
        { id: 1, name: "Mock / Small", is_local: true, supports_stream: true },
        { id: 2, name: "Cloud / Large", is_local: false, supports_stream: true },
    ],
    default_model_id: 1,
    budget: { state: "ok", budget: false, percent: 0 },
};
const PROMPTS = [
    { id: 11, name: "Summarise this document", command: "summary", is_shared: true, specific: false },
    { id: 12, name: "Draft a reply", command: "reply", is_shared: true, specific: false },
];

function mockServer({ config = CONFIG } = {}) {
    onRpc("get_client_config", () => config);
    onRpc("get_for_panel", () => PROMPTS);
    onRpc("render_for_panel", () => "Summarise this document in a few bullet points.");
}

function mockStream(lines) {
    const requests = [];
    patchWithCleanup(browser, {
        fetch(url, options) {
            if (url !== STREAM_URL) {
                return super.fetch(...arguments);
            }
            requests.push(JSON.parse(options.body.get("payload")));
            return Promise.resolve(streamResponse(lines.map((line) => JSON.stringify(line) + "\n")));
        },
    });
    return requests;
}

const ANSWER = [
    { type: "start", conversation_id: 5, title: "Hello", user_message_id: 100, assistant_message_id: 101, warning: false },
    { type: "delta", text: "Hi **there**" },
    {
        type: "done",
        message: { id: 101, role: "assistant", content: "Hi **there**", state: "done", error: false, model: "Mock / Small", tokens: 12, cost: 0, currency_id: false },
    },
];

async function openPanel() {
    await mountWithCleanup(AssistantPanel, { noMainContainer: true });
    await getService("ai_kit_community.assistant").open();
    await animationFrame();
}

test("the panel is closed until opened", async () => {
    mockServer();
    await mountWithCleanup(AssistantPanel, { noMainContainer: true });
    expect(".o_ai_kit_community_panel").toHaveCount(0);
    await getService("ai_kit_community.assistant").open();
    await animationFrame();
    expect(".o_ai_kit_community_panel").toHaveCount(1);
    expect(document.body).toHaveClass("o_ai_kit_community_open");
    expect(queryAllTexts(".o_ai_kit_community_suggestion")).toEqual([
        "Summarise this document\n/summary",
        "Draft a reply\n/reply",
    ]);
    await click(".o_ai_kit_community_close");
    await animationFrame();
    expect(".o_ai_kit_community_panel").toHaveCount(0);
    expect(document.body).not.toHaveClass("o_ai_kit_community_open");
});

test("sending a question renders the streamed answer", async () => {
    mockServer();
    const requests = mockStream(ANSWER);
    await openPanel();
    expect(".o_ai_kit_community_send").not.toBeEnabled();
    await click(".o_ai_kit_community_input");
    await edit("Hello");
    await animationFrame();
    expect(".o_ai_kit_community_send").toBeEnabled();
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(requests).toEqual([
        { conversation_id: null, text: "Hello", model_id: 1, context: null, regenerate: false, resume: false },
    ]);
    expect(".o_ai_kit_community_message_user .o_ai_kit_community_bubble").toHaveText("Hello");
    expect(".o_ai_kit_community_answer strong").toHaveText("there");
    expect(".o_ai_kit_community_title").toHaveText("Hello");
    expect(".o_ai_kit_community_input").toHaveValue("");
    expect(".o_ai_kit_community_regenerate").toHaveCount(1);
    expect(".o_ai_kit_community_log_note").toHaveCount(0, {
        message: "posting needs a document the question was asked about",
    });
});

test("stop shows while streaming and aborts the request", async () => {
    mockServer();
    let aborted = false;
    patchWithCleanup(browser, {
        fetch(url, options) {
            if (url !== STREAM_URL) {
                return super.fetch(...arguments);
            }
            return new Promise((resolve, reject) => {
                options.signal.addEventListener("abort", () => {
                    aborted = true;
                    const error = new Error("aborted");
                    error.name = "AbortError";
                    reject(error);
                });
            });
        },
    });
    await openPanel();
    await click(".o_ai_kit_community_input");
    await edit("Long question");
    await press("Enter");
    await animationFrame();
    expect(".o_ai_kit_community_stop").toHaveCount(1);
    expect(".o_ai_kit_community_send").toHaveCount(0);
    await click(".o_ai_kit_community_stop");
    await animationFrame();
    await animationFrame();
    expect(aborted).toBe(true);
    expect(".o_ai_kit_community_stop").toHaveCount(0);
    expect(".o_ai_kit_community_message_assistant").toHaveText(/Stopped/);
});

test("a refused turn shows the server message", async () => {
    mockServer();
    mockStream([{ type: "error", message: 'The AI budget "Team" is used up for this period.' }]);
    await openPanel();
    await click(".o_ai_kit_community_input");
    await edit("Hello");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(".o_ai_kit_community_error").toHaveText('The AI budget "Team" is used up for this period.');
});

test("a suggested prompt is rendered by the server then sent", async () => {
    mockServer();
    const requests = mockStream(ANSWER);
    await openPanel();
    await click(".o_ai_kit_community_suggestion:first");
    await animationFrame();
    await animationFrame();
    expect(requests[0].text).toBe("Summarise this document in a few bullet points.");
});

test("slash commands are suggested and fill the input", async () => {
    mockServer();
    await openPanel();
    await click(".o_ai_kit_community_input");
    await edit("/re");
    await animationFrame();
    expect(queryAllTexts(".o_ai_kit_community_commands .list-group-item")).toEqual(["/reply Draft a reply"]);
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(".o_ai_kit_community_input").toHaveValue("Summarise this document in a few bullet points.");
    expect(".o_ai_kit_community_message").toHaveCount(0, { message: "the prompt is not sent until confirmed" });
});

test("the chosen model is sent with the question", async () => {
    mockServer();
    const requests = mockStream(ANSWER);
    await openPanel();
    expect(queryAllTexts(".o_ai_kit_community_model option")).toEqual(["Mock / Small (local)", "Cloud / Large"]);
    await click(".o_ai_kit_community_model");
    document.querySelector(".o_ai_kit_community_model").value = "2";
    document.querySelector(".o_ai_kit_community_model").dispatchEvent(new Event("change"));
    await click(".o_ai_kit_community_input");
    await edit("Hello");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(requests[0].model_id).toBe(2);
});

test("blocked states disable the composer", async () => {
    mockServer({ config: { ...CONFIG, disabled: true } });
    await openPanel();
    expect(".o_ai_kit_community_panel .alert-warning").toHaveText("AI Kit is turned off by your administrator.");
    expect(".o_ai_kit_community_input").not.toBeEnabled();
});

test("without a model an administrator is sent to the providers", async () => {
    mockServer({ config: { ...CONFIG, models: [], default_model_id: false } });
    await openPanel();
    expect(".o_ai_kit_community_setup").toHaveText(/No AI model is configured yet/);
    expect(".o_ai_kit_community_setup button").toHaveText("Connect a provider");
    expect(".o_ai_kit_community_input").not.toBeEnabled();
});

test("history lists, opens and searches conversations", async () => {
    mockServer();
    const domains = [];
    onRpc("ai.kit.conversation", "search_read", ({ kwargs }) => {
        domains.push(kwargs.domain);
        return [
            { id: 5, name: "Quarterly figures", is_pinned: true, last_activity: "2026-11-01 10:00:00" },
            { id: 6, name: "Reply to Azure", is_pinned: false, last_activity: "2026-10-01 10:00:00" },
        ];
    });
    onRpc("ai.kit.conversation", "read", () => [{ id: 6, name: "Reply to Azure", model_id: false }]);
    onRpc("get_messages", () => [
        { id: 1, role: "user", content: "Draft it", state: "done", context_label: "Contact: Azure" },
        { id: 2, role: "assistant", content: "Dear Azure", state: "done", error: false, tokens: 5, cost: 0, currency_id: false },
    ]);
    await openPanel();
    await click(".o_ai_kit_community_history");
    await animationFrame();
    expect(queryAllTexts(".o_ai_kit_community_history_open")).toEqual(["Quarterly figures", "Reply to Azure"]);
    await click(".o_ai_kit_community_history_search");
    await edit("azure");
    await advanceTime(300);
    await animationFrame();
    expect(domains[0]).toEqual([["origin", "not in", ["test", "mcp", "handoff"]]], {
        message: "test runs and the bookkeeping of outside programs are left out",
    });
    expect(domains.at(-1)).toEqual([
        ["origin", "not in", ["test", "mcp", "handoff"]],
        "|",
        ["name", "ilike", "azure"],
        ["message_ids.content", "ilike", "azure"],
    ]);
    await click(".o_ai_kit_community_history_open:last");
    await animationFrame();
    await animationFrame();
    expect(".o_ai_kit_community_title").toHaveText("Reply to Azure");
    expect(".o_ai_kit_community_answer").toHaveText("Dear Azure");
    expect(".o_ai_kit_community_log_note").toHaveCount(1);
    expect(".o_ai_kit_community_send_message").toHaveCount(1);
});

test("a custom assistant is chosen before the first message and kept afterwards", async () => {
    mockServer({
        config: {
            ...CONFIG,
            assistants: [
                { id: 7, name: "Desk Helper", description: "Answers about contacts" },
                { id: 8, name: "Analyst", description: "" },
            ],
        },
    });
    const requests = mockStream(ANSWER);
    await openPanel();
    expect(queryAllTexts(".o_ai_kit_community_assistant option")).toEqual(["General assistant", "Desk Helper", "Analyst"]);
    await click(".o_ai_kit_community_assistant");
    await select("7");
    await click(".o_ai_kit_community_input");
    await edit("Hello");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(requests[0].context).toEqual({ assistant_id: 7 });
    expect(".o_ai_kit_community_assistant").not.toBeEnabled({
        message: "the assistant of a conversation cannot change once it started",
    });
    await click(".o_ai_kit_community_new");
    await animationFrame();
    expect(".o_ai_kit_community_assistant").toBeEnabled();
    expect(".o_ai_kit_community_assistant").toHaveValue("7", { message: "a new conversation keeps the choice" });
});

test("without custom assistants there is no picker", async () => {
    mockServer();
    await openPanel();
    expect(".o_ai_kit_community_assistant").toHaveCount(0);
});

