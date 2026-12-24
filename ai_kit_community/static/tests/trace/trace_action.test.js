import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { TraceAction } from "@ai_kit_community/trace/trace_action";

defineMailModels();

const TRACE = {
    assistant: "Desk Helper",
    question: "Who is our contact?",
    answer: "It is Azure Interior.",
    state: "done",
    limit_hit: "steps",
    recorded: true,
    tokens: 150,
    cost: 0.0012,
    duration_ms: 2500,
    steps: [
        { kind: "model", round: 1, title: "Mock / Small", sent: "[system]\nYou are Desk Helper", received: "", tools: "search_records", tokens: 100, cost: 0.001, duration_ms: 1200 },
        { kind: "tool", round: 1, title: "Search records: Contact", tool: "search_records", risk: "read", state: "done", sent: '{"model": "res.partner"}', received: '{"total": 1}', duration_ms: 300 },
        { kind: "model", round: 2, title: "Mock / Small", sent: '[tool]\n{"total": 1}', received: "It is Azure Interior.", tools: "", tokens: 50, cost: 0.0002, duration_ms: 1000 },
    ],
};

function mountTrace(trace = TRACE, params = { message_id: 4 }) {
    const asked = [];
    onRpc("ai.kit.message", "get_trace", ({ args }) => {
        asked.push(args[0]);
        return trace;
    });
    return mountWithCleanup(TraceAction, { props: { action: { params } } }).then(() => asked);
}

test("a trace lists every step with what was sent and what came back", async () => {
    const asked = await mountTrace();
    expect(asked).toEqual([[4]]);
    expect(".o_ai_kit_community_trace h1").toHaveText("Trace: Desk Helper");
    expect(".o_ai_kit_community_trace_step").toHaveCount(3);
    expect(queryAllTexts(".o_ai_kit_community_trace_kind")).toEqual(["Model", "Tool", "Model"]);
    expect(".o_ai_kit_community_trace_limit").toHaveText("Stopped by a limit: step limit");
    expect(".o_ai_kit_community_trace_summary").toHaveText(/3 steps\s*150 tokens/);
    expect(".o_ai_kit_community_trace_state").toHaveText("Done");
    expect(".o_ai_kit_community_trace_step:eq(1) button").toHaveAttribute("aria-expanded", "false");
    expect(".o_ai_kit_community_trace_step pre").toHaveCount(0, { message: "steps are folded at first" });
    await click(".o_ai_kit_community_trace_step:eq(1) button");
    await animationFrame();
    expect(".o_ai_kit_community_trace_step:eq(1) button").toHaveAttribute("aria-expanded", "true");
    expect(queryAllTexts(".o_ai_kit_community_trace_step:eq(1) pre")).toEqual(['{"model": "res.partner"}', '{"total": 1}']);
    await click(".o_ai_kit_community_trace_step:eq(1) button");
    await animationFrame();
    expect(".o_ai_kit_community_trace_step pre").toHaveCount(0);
});

test("an answer whose model calls were not kept says so", async () => {
    await mountTrace({ ...TRACE, recorded: false, limit_hit: false, steps: [TRACE.steps[1]] });
    expect(".o_ai_kit_community_trace_unrecorded").toHaveText(/were not kept/);
    expect(".o_ai_kit_community_trace_step").toHaveCount(1);
});

test("a trace that cannot be read shows the reason", async () => {
    onRpc("ai.kit.message", "get_trace", () => {
        throw new Error("You are not allowed to read this answer.");
    });
    await mountWithCleanup(TraceAction, { props: { action: { params: { message_id: 4 } } } });
    expect(".o_ai_kit_community_trace_error").toHaveText("You are not allowed to read this answer.");
    expect(".o_ai_kit_community_trace_step").toHaveCount(0);
});

test("opened without an answer, the page explains where traces come from", async () => {
    await mountWithCleanup(TraceAction, { props: { action: { params: {} } } });
    expect(".o_ai_kit_community_trace_error").toHaveText(/Open a trace from a run/);
});
