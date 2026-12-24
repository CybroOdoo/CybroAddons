import { expect, test } from "@odoo/hoot";
import { click, edit, press, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { getService, mockService, mountWithCleanup, onRpc, patchWithCleanup } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { browser } from "@web/core/browser/browser";
import { STREAM_URL } from "@ai_kit_community/assistant/stream_client";
import { AssistantPanel } from "@ai_kit_community/assistant/assistant_panel";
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
};
const LOOKUP = { id: 20, key: "search_records", title: "Search records: Contact", risk: "read", state: "done", summary: "1 of 1 records", preview: {}, can_undo: false, client_action: false };
const VIEW = {
    id: 23, key: "open_view", title: "Open view: Contact", risk: "read", state: "done", summary: "Opened: By job", preview: {}, can_undo: false,
    client_action: { type: "ir.actions.act_window", name: "By job", res_model: "res.partner", views: [[false, "pivot"]] },
};
const row = (after) => ({ key: "function", target: "values", label: "Job Position", type: "char", selection: [], editable: true, value: after, before: "Buyer", after });
const change = (id, state, extra = {}) => ({
    id, key: "update_record", title: `Update contact ${id}`, risk: "write", state, summary: state === "done" ? "Updated" : "",
    preview: { rows: [row("Director")], records: [] }, can_undo: true, client_action: false, ...extra,
});
const message = (state, content, tool_calls) => ({
    id: 101, role: "assistant", content, state, error: false, model: "Mock / Small", tokens: 9, cost: 0, currency_id: false, tool_calls, feedback: false,
});
const START = { type: "start", conversation_id: 5, title: "Promote", user_message_id: 100, assistant_message_id: 101, warning: false };

/** Each stream request is answered by the next list of lines. */
function mockStreams(...streams) {
    const requests = [];
    patchWithCleanup(browser, {
        fetch(url, options) {
            if (url !== STREAM_URL) {
                return super.fetch(...arguments);
            }
            requests.push(JSON.parse(options.body.get("payload")));
            const lines = streams.shift() || [];
            return Promise.resolve(streamResponse(lines.map((line) => JSON.stringify(line) + "\n")));
        },
    });
    return requests;
}

async function ask(text = "Promote them") {
    onRpc("get_client_config", () => CONFIG);
    onRpc("get_for_panel", () => []);
    await mountWithCleanup(AssistantPanel, { noMainContainer: true });
    await getService("ai_kit_community.assistant").open();
    await animationFrame();
    await click(".o_ai_kit_community_input");
    await edit(text);
    await press("Enter");
    await animationFrame();
    await animationFrame();
}

test("approving an action carries it out and lets the assistant continue", async () => {
    const pending = [LOOKUP, change(21, "pending")];
    const requests = mockStreams(
        [START, { type: "delta", text: "I will update it." }, { type: "tools", calls: pending }, { type: "done", message: message("waiting", "I will update it.", pending) }],
        [{ ...START }, { type: "delta", text: "Done." }, { type: "done", message: message("done", "I will update it.\n\nDone.", [LOOKUP, change(21, "done")]) }]
    );
    const approvals = [];
    onRpc("ai.kit.tool.call", "action_approve", ({ args, kwargs }) => {
        approvals.push([args[0], kwargs.edits]);
        return [change(21, "done")];
    });
    mockService("action", { doAction() {} });
    await ask();
    expect(queryAllTexts(".o_ai_kit_community_lookups li")).toEqual(["Search records: Contact · 1 of 1 records"]);
    expect(".o_ai_kit_community_card").toHaveCount(1);
    expect(".o_ai_kit_community_waiting").toHaveCount(1);
    expect(".o_ai_kit_community_approve_all").toHaveCount(0, { message: "one action needs no bulk button" });
    await click(".o_ai_kit_community_approve");
    await animationFrame();
    await animationFrame();
    await animationFrame();
    expect(approvals).toEqual([[[21], { 21: [] }]]);
    expect(requests.length).toBe(2);
    expect(requests[1]).toEqual({ conversation_id: 5, text: "", model_id: 1, context: null, regenerate: false, resume: true });
    expect(".o_ai_kit_community_card .badge").toHaveText("Done");
    expect(".o_ai_kit_community_undo").toHaveCount(1);
    expect(".o_ai_kit_community_answer").toHaveText(/Done\./);
    expect(".o_ai_kit_community_waiting").toHaveCount(0);
});

test("several actions are approved as one plan; rejecting also resumes", async () => {
    const pending = [change(21, "pending"), change(22, "pending")];
    const requests = mockStreams(
        [START, { type: "tools", calls: pending }, { type: "done", message: message("waiting", "", pending) }],
        [{ ...START }, { type: "delta", text: "Left as is." }, { type: "done", message: message("done", "Left as is.", [change(21, "rejected"), change(22, "rejected")]) }]
    );
    const rejected = [];
    onRpc("ai.kit.tool.call", "action_reject", ({ args }) => {
        rejected.push(args[0]);
        return [change(21, "rejected", { can_undo: false }), change(22, "rejected", { can_undo: false })];
    });
    await ask();
    expect(".o_ai_kit_community_card").toHaveCount(2);
    expect(".o_ai_kit_community_approve_all").toHaveText("Approve all (2)");
    await click(".o_ai_kit_community_cards > div > .btn-light");
    await animationFrame();
    await animationFrame();
    await animationFrame();
    expect(rejected).toEqual([[21, 22]]);
    expect(requests.length).toBe(2);
    expect(queryAllTexts(".o_ai_kit_community_card .badge")).toEqual(["Rejected", "Rejected"]);
});

test("a view the assistant opens is opened in the web client, and answers can be rated", async () => {
    mockStreams([START, { type: "tools", calls: [VIEW] }, { type: "delta", text: "Most are buyers." }, { type: "done", message: message("done", "Most are buyers.", [VIEW]) }]);
    const opened = [];
    const feedback = [];
    onRpc("ai.kit.message", "set_feedback", ({ args, kwargs }) => {
        feedback.push([args[1], kwargs.reason]);
        return true;
    });
    mockService("action", {
        doAction(action) {
            opened.push(action.name);
        },
    });
    await ask("Analyse contacts by job");
    expect(opened).toEqual(["By job"]);
    await click(".o_ai_kit_community_feedback_up");
    await animationFrame();
    expect(".o_ai_kit_community_feedback_up").toHaveClass("btn-success");
    await click(".o_ai_kit_community_feedback_down");
    await animationFrame();
    await click(".o_ai_kit_community_feedback_form input");
    await edit("Wrong grouping");
    await click(".o_ai_kit_community_feedback_send");
    await animationFrame();
    expect(feedback).toEqual([["up", ""], ["down", "Wrong grouping"]]);
    expect(".o_ai_kit_community_feedback_down").toHaveClass("btn-danger");
    expect(".o_ai_kit_community_feedback_form").toHaveCount(0);
});
