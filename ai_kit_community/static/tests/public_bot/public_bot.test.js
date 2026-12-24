import { expect, test } from "@odoo/hoot";
import { click, edit, press, queryAllTexts } from "@odoo/hoot-dom";
import { advanceTime, animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { PublicBot } from "@ai_kit_community/public_bot/public_bot";

defineMailModels();

const BOT = {
    id: 3,
    name: "Shop Bot",
    greeting: "Hello! How can I help you?",
    disclosure: "You are chatting with an AI assistant. Its answers can be wrong.",
    handoff: true,
    max_length: 1000,
};

function mockBot({ start = { token: "t".repeat(40), bot: BOT } } = {}) {
    const calls = [];
    onRpc("/ai_kit_community/bot/start", async (request) => {
        calls.push(["start", (await request.json()).params]);
        return start;
    });
    onRpc("/ai_kit_community/bot/message", async (request) => {
        const { params } = await request.json();
        calls.push(["message", params]);
        return {
            state: "bot",
            messages: [
                { id: 1, role: "visitor", content: params.text, citations: [] },
                { id: 2, role: "bot", content: "We open at nine [1].", citations: [{ ref: 1, title: "Hours", url: "https://example.com/hours" }] },
            ],
        };
    });
    onRpc("/ai_kit_community/bot/handoff", async (request) => {
        const { params } = await request.json();
        calls.push(["handoff", params]);
        return { state: "human", messages: [{ id: 3, role: "system", content: "A person has been asked to join.", citations: [] }] };
    });
    return calls;
}

async function openChat() {
    await mountWithCleanup(PublicBot, { props: { botId: 3, name: "Shop Bot" } });
    await click(".o_ai_kit_community_bot_toggle");
    await animationFrame();
}

test("the visitor is told it is an AI before writing anything", async () => {
    const calls = mockBot();
    await mountWithCleanup(PublicBot, { props: { botId: 3, name: "Shop Bot" } });
    expect(".o_ai_kit_community_bot_window").toHaveCount(0);
    expect(calls).toEqual([], { message: "no chat is started until the visitor opens the window" });
    await click(".o_ai_kit_community_bot_toggle");
    await animationFrame();
    expect(calls).toEqual([["start", { bot_id: 3 }]]);
    expect(".o_ai_kit_community_bot_notice").toHaveText(BOT.disclosure);
    expect(".o_ai_kit_community_bot_message").toHaveText("Hello! How can I help you?");
    expect(".o_ai_kit_community_bot_send").not.toBeEnabled();
});

test("a question is answered with its sources", async () => {
    const calls = mockBot();
    await openChat();
    await click(".o_ai_kit_community_bot_input");
    await edit("When do you open?");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(calls.at(-1)).toEqual(["message", { token: "t".repeat(40), text: "When do you open?", after: 0 }]);
    expect(queryAllTexts(".o_ai_kit_community_bot_text")).toEqual(["When do you open?", "We open at nine [1]."]);
    expect(".o_ai_kit_community_bot_message a").toHaveAttribute("href", "https://example.com/hours");
    expect(".o_ai_kit_community_bot_message a").toHaveAttribute("rel", "noopener nofollow");
    expect(".o_ai_kit_community_bot_input").toHaveValue("");
});

test("an answer is shown as text, never as markup", async () => {
    mockBot();
    onRpc("/ai_kit_community/bot/message", () => ({
        state: "bot",
        messages: [{ id: 2, role: "bot", content: '<img src=x onerror="window.hacked = true">', citations: [] }],
    }));
    await openChat();
    await click(".o_ai_kit_community_bot_input");
    await edit("Hi");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(".o_ai_kit_community_bot_text img").toHaveCount(0);
    expect(".o_ai_kit_community_bot_text:last").toHaveText('<img src=x onerror="window.hacked = true">');
});

test("the visitor can ask for a person", async () => {
    const calls = mockBot();
    await openChat();
    await click(".o_ai_kit_community_bot_person");
    await animationFrame();
    await click(".o_ai_kit_community_bot_name");
    await edit("Ada");
    await click(".o_ai_kit_community_bot_handoff_send");
    await animationFrame();
    await animationFrame();
    expect(calls.at(-1)).toEqual(["handoff", { token: "t".repeat(40), name: "Ada", email: "", after: 0 }]);
    expect(".o_ai_kit_community_bot_notice_line").toHaveText("A person has been asked to join.");
    expect(".o_ai_kit_community_bot_person").toHaveCount(0, { message: "the offer disappears once a person was asked" });
});

test("a refusal from the server is shown and the message is kept for another try", async () => {
    mockBot();
    onRpc("/ai_kit_community/bot/message", () => ({ error: "You have reached the message limit." }));
    await openChat();
    await click(".o_ai_kit_community_bot_input");
    await edit("One more");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(".o_ai_kit_community_bot_error").toHaveText("You have reached the message limit.");
    expect(".o_ai_kit_community_bot_input").toHaveValue("One more");
    expect(".o_ai_kit_community_bot_text").toHaveCount(0);
});

test("an unavailable bot says so", async () => {
    mockBot({ start: { error: "This chat is not available." } });
    await openChat();
    expect(".o_ai_kit_community_bot_error").toHaveText("This chat is not available.");
    expect(".o_ai_kit_community_bot_input").toHaveCount(0);
});

test("answers of a person are fetched while one has the chat, and not after the window is gone", async () => {
    mockBot();
    const polls = [];
    onRpc("/ai_kit_community/bot/handoff", () => ({
        state: "human",
        messages: [{ id: 3, role: "system", content: "A person has been asked to join.", citations: [] }],
    }));
    onRpc("/ai_kit_community/bot/poll", async (request) => {
        const { params } = await request.json();
        polls.push(params.after);
        return polls.length === 1
            ? { state: "human", messages: [{ id: 4, role: "operator", content: "Hello, Ada here.", citations: [] }] }
            : { state: "human", messages: [] };
    });
    const component = await mountWithCleanup(PublicBot, { props: { botId: 3, name: "Shop Bot" } });
    await click(".o_ai_kit_community_bot_toggle");
    await animationFrame();
    await click(".o_ai_kit_community_bot_person");
    await animationFrame();
    await click(".o_ai_kit_community_bot_handoff_send");
    await animationFrame();
    expect(polls).toEqual([]);
    await advanceTime(5100);
    await animationFrame();
    expect(polls).toEqual([3]);
    expect(queryAllTexts(".o_ai_kit_community_bot_text")).toEqual(["Hello, Ada here."]);
    await advanceTime(5100);
    expect(polls).toEqual([3, 4], { message: "the next look starts after the last message seen" });
    component.stopPolling();
    component.isDestroyed = true;
    await advanceTime(11000);
    expect(polls).toHaveLength(2);
});

test("a network failure leaves the chat usable", async () => {
    mockBot();
    onRpc("/ai_kit_community/bot/message", () => {
        throw new Error("offline");
    });
    await openChat();
    await click(".o_ai_kit_community_bot_input");
    await edit("Hello");
    await press("Enter");
    await animationFrame();
    await animationFrame();
    expect(".o_ai_kit_community_bot_error").toHaveText("The chat is not available right now.");
    expect(".o_ai_kit_community_bot_input").toHaveValue("Hello");
    expect(".o_ai_kit_community_bot_input").toBeEnabled();
});
