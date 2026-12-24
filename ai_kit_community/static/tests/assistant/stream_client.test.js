import { describe, expect, test } from "@odoo/hoot";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";

import { browser } from "@web/core/browser/browser";
import { STREAM_URL, streamChat } from "@ai_kit_community/assistant/stream_client";
import { streamResponse } from "./stream_helpers";

describe.current.tags("headless");

test("events are parsed across chunk boundaries", async () => {
    let request;
    patchWithCleanup(browser, {
        fetch: async (url, options) => {
            request = { url, options };
            return streamResponse([
                '{"type": "start", "conversation_id": 7}\n{"type": "del',
                'ta", "text": "Hé"}\n\n',
                '{"type": "done", "message": {"id": 1}}',
            ]);
        },
    });
    const events = [];
    await streamChat({ text: "Hello" }, { onEvent: (event) => events.push(event) });
    expect(request.url).toBe(STREAM_URL);
    expect(request.options.method).toBe("POST");
    expect(JSON.parse(request.options.body.get("payload"))).toEqual({ text: "Hello" });
    expect(request.options.body.has("csrf_token")).toBe(true);
    expect(events).toEqual([
        { type: "start", conversation_id: 7 },
        { type: "delta", text: "Hé" },
        { type: "done", message: { id: 1 } },
    ]);
});

test("a failed request rejects", async () => {
    patchWithCleanup(browser, { fetch: async () => streamResponse([], 500) });
    await expect(streamChat({}, { onEvent: () => {} })).rejects.toThrow();
});
