import { expect, test } from "@odoo/hoot";
import { click, edit, press, queryAllTexts, select } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { getService, mockService, mountWithCleanup, onRpc, patchWithCleanup } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { browser } from "@web/core/browser/browser";
import { STREAM_URL } from "@ai_kit_community/assistant/stream_client";
import { AssistantPanel } from "@ai_kit_community/assistant/assistant_panel";
import { speakableText } from "@ai_kit_community/assistant/assistant_service";
import { SPEECH_URL, TRANSCRIBE_URL, readAloud, transcribe } from "@ai_kit_community/assistant/voice";
import { streamResponse } from "./stream_helpers";

defineMailModels();

const CONFIG = {
    enabled: true,
    disabled: false,
    is_manager: false,
    is_admin: false,
    models: [{ id: 1, name: "Mock / Small", is_local: true, supports_stream: true }],
    default_model_id: 1,
    tools_enabled: true,
    budget: { state: "ok", budget: false, percent: 0 },
    collections: [
        { id: 4, name: "Handbook", is_strict: false },
        { id: 5, name: "Product sheets", is_strict: true },
    ],
    has_transcription: false,
    has_speech: false,
    has_image: true,
};
const START = { type: "start", conversation_id: 5, title: "Returns", user_message_id: 100, assistant_message_id: 101, warning: false };
const RECORD_SOURCE = { ref: 1, chunk_id: 9, title: "Returns policy", collection: "Handbook", excerpt: "Thirty days…", res_model: "res.partner", res_id: 12, attachment_id: false, url: false };
const FILE_SOURCE = { ref: 2, chunk_id: 10, title: "Warranty.pdf", collection: "Handbook", excerpt: "Two years…", res_model: false, res_id: false, attachment_id: 33, url: false };
const answer = (extra = {}) => ({
    id: 101, role: "assistant", content: "Thirty days [1], two years [2].", state: "done", error: false, model: "Mock / Small",
    tokens: 9, cost: 0, currency_id: false, tool_calls: [], feedback: false, citations: [], images: [], ...extra,
});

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

async function openPanel(config = CONFIG) {
    onRpc("get_client_config", () => config);
    onRpc("get_for_panel", () => []);
    await mountWithCleanup(AssistantPanel, { noMainContainer: true });
    await getService("ai_kit_community.assistant").open();
    await animationFrame();
}

async function send(text) {
    await click(".o_ai_kit_community_input");
    await edit(text);
    await press("Enter");
    await animationFrame();
    await animationFrame();
}

test("a chosen collection is sent with the question and its sources can be opened", async () => {
    const requests = mockStream([START, { type: "delta", text: "Thirty days [1], two years [2]." }, { type: "done", message: answer({ citations: [RECORD_SOURCE, FILE_SOURCE] }) }]);
    const opened = [];
    const windows = [];
    mockService("action", {
        doAction(action) {
            opened.push([action.res_model, action.res_id]);
        },
    });
    patchWithCleanup(window, {
        open(url) {
            windows.push(url);
        },
    });
    await openPanel();
    expect(queryAllTexts(".o_ai_kit_community_collection option")).toEqual(["No knowledge", "Handbook", "Product sheets"]);
    await click(".o_ai_kit_community_collection");
    await select("4");
    await send("How long is the return period?");
    expect(requests[0].context).toEqual({ collection_ids: [4] });
    expect(queryAllTexts(".o_ai_kit_community_citation")).toEqual(["[1]Returns policy · Handbook", "[2]Warranty.pdf · Handbook"]);
    await click(".o_ai_kit_community_citation:first");
    expect(opened).toEqual([["res.partner", 12]]);
    await click(".o_ai_kit_community_citation:last");
    expect(windows).toEqual(["/web/content/33?download=true"]);
});

test("without collections the knowledge picker is not shown", async () => {
    await openPanel({ ...CONFIG, collections: [] });
    expect(".o_ai_kit_community_collection").toHaveCount(0);
    expect(".o_ai_kit_community_mic").toHaveCount(0, { message: "dictation needs a speech-to-text model" });
});

test("a file handed to the assistant goes with the next question only", async () => {
    const requests = mockStream([START, { type: "done", message: answer() }]);
    await openPanel();
    const closed = [];
    await getService("ai_kit_community.assistant").askAboutFile({ id: 77, name: "contract.pdf" }, () => closed.push(true));
    await animationFrame();
    expect(closed).toEqual([true]);
    expect(".o_ai_kit_community_file").toHaveText("contract.pdf");
    await send("What is the notice period?");
    expect(requests[0].context).toEqual({ attachment_id: 77 });
    expect(".o_ai_kit_community_message_user .badge").toHaveText("contract.pdf");
    expect(".o_ai_kit_community_file").toHaveCount(0);
});

test("image mode creates a picture marked as AI-generated", async () => {
    const calls = [];
    onRpc("ai.kit.conversation", "generate_image", ({ args }) => {
        calls.push(args);
        return {
            conversation_id: 8,
            title: "A red bicycle",
            messages: [
                { id: 200, role: "user", content: "A red bicycle", state: "done" },
                answer({ id: 201, content: "Here is the image.", images: [{ id: 55, name: "AI-generated image a1b2.png" }] }),
            ],
        };
    });
    await openPanel();
    await click(".o_ai_kit_community_image_mode");
    await animationFrame();
    expect(".o_ai_kit_community_input").toHaveAttribute("placeholder", "Describe the image to create…");
    await send("A red bicycle");
    expect(calls).toEqual([[[], "A red bicycle"]]);
    // The test runner swaps image sources for a placeholder, so the link is what identifies the picture.
    expect(".o_ai_kit_community_images a").toHaveAttribute("href", "/web/content/55?download=true");
    expect(".o_ai_kit_community_images img").toHaveAttribute("alt", "AI-generated image a1b2.png");
    expect(".o_ai_kit_community_images .badge").toHaveText("AI-generated");
    expect(".o_ai_kit_community_regenerate").toHaveCount(0, { message: "an image is not regenerated as text" });
});

test("text is cleaned before it is read aloud", () => {
    expect(speakableText("## Title\n\n**Thirty** days [1], see `code`.\n\n```\nskip me\n```")).toBe("Title Thirty days , see code.");
});

test("dictation uploads the recording and returns its text", async () => {
    const seen = [];
    patchWithCleanup(window, {
        fetch(url, options) {
            seen.push([url, options.body.get("audio").name]);
            return Promise.resolve(new Response(JSON.stringify(seen.length === 1 ? { text: "Call back Monday" } : { error: "Too long" })));
        },
    });
    expect(await transcribe(new Blob(["x"], { type: "audio/webm" }))).toBe("Call back Monday");
    expect(seen).toEqual([[TRANSCRIBE_URL, "dictation.webm"]]);
    await expect(transcribe(new Blob(["x"], { type: "audio/ogg" }))).rejects.toThrow("Too long");
});

test("without a read-aloud model the browser's own voice is used", async () => {
    const spoken = [];
    patchWithCleanup(window, {
        fetch(url) {
            expect(url).toBe(SPEECH_URL);
            return Promise.resolve(new Response(null, { status: 204 }));
        },
    });
    patchWithCleanup(window.speechSynthesis, {
        cancel() {},
        speak(utterance) {
            spoken.push(utterance.text);
        },
    });
    const reading = await readAloud("Thirty days.", () => {});
    expect(spoken).toEqual(["Thirty days."]);
    expect(typeof reading.stop).toBe("function");
});
