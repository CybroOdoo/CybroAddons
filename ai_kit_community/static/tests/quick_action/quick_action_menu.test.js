import { beforeEach, expect, test } from "@odoo/hoot";
import { click, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { getService, mockService, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { QuickActionMenu, clearQuickActionCache, loadQuickActions } from "@ai_kit_community/quick_action/quick_action_menu";

defineMailModels();
beforeEach(clearQuickActionCache);

const ACTIONS = [
    { id: 1, name: "Summarise this lead", prompt: "Summarise this lead in five lines." },
    { id: 2, name: "Suggest the next step", prompt: "What is the best next step?" },
];

test("quick actions hand the record to the assistant with their request", async () => {
    const loads = [];
    const asked = [];
    onRpc("ai.kit.quick.action", "get_for_model", ({ args }) => {
        loads.push(args[0]);
        return ACTIONS;
    });
    mockService("ai_kit_community.assistant", {
        open(options) {
            asked.push(options);
        },
    });
    await mountWithCleanup(QuickActionMenu, { componentEnv: { searchModel: { resModel: "crm.lead" } } });
    await animationFrame();
    expect(queryAllTexts(".o_ai_kit_community_quick_action")).toEqual(["Summarise this lead", "Suggest the next step"]);
    await click(".o_ai_kit_community_quick_action:last");
    expect(asked).toEqual([
        { prompt: "What is the best next step?", send: true, newConversation: true, assistantId: null },
    ]);
    await loadQuickActions(getService("orm"), "crm.lead");
    expect(loads).toEqual(["crm.lead"], { message: "the actions of a model are loaded once" });
});

test("a failed load is not remembered", async () => {
    let attempts = 0;
    onRpc("ai.kit.quick.action", "get_for_model", () => {
        attempts++;
        if (attempts === 1) {
            throw new Error("offline");
        }
        return ACTIONS;
    });
    await mountWithCleanup(QuickActionMenu, { componentEnv: { searchModel: { resModel: "crm.lead" } } });
    await animationFrame();
    expect(".o_ai_kit_community_quick_action").toHaveCount(0);
    expect(await loadQuickActions(getService("orm"), "crm.lead")).toEqual(ACTIONS);
});

test("an action built for a custom assistant opens that assistant", async () => {
    const asked = [];
    onRpc("ai.kit.quick.action", "get_for_model", () => [
        { id: 3, name: "Ask the desk", prompt: "Check this contact", kind: "prompt", assistant_id: 7 },
    ]);
    mockService("ai_kit_community.assistant", {
        open(options) {
            asked.push(options);
        },
    });
    await mountWithCleanup(QuickActionMenu, { componentEnv: { searchModel: { resModel: "res.partner" } } });
    await animationFrame();
    await click(".o_ai_kit_community_quick_action");
    expect(asked[0].assistantId).toBe(7);
});

test("the resume check opens its own screen and asks the assistant nothing", async () => {
    const asked = [];
    const opened = [];
    const prepared = [];
    onRpc("ai.kit.quick.action", "get_for_model", () => [
        { id: 4, name: "Check the resume against the job", prompt: "", kind: "requirement_check", assistant_id: false },
    ]);
    onRpc("ai.kit.requirement.check", "open_for", ({ args }) => {
        prepared.push(args);
        return { type: "ir.actions.act_window", res_model: "ai.kit.requirement.check", res_id: 9, views: [[false, "form"]] };
    });
    mockService("ai_kit_community.assistant", {
        open(options) {
            asked.push(options);
        },
    });
    mockService("action", {
        doAction(action) {
            opened.push(action.res_id);
        },
    });
    await mountWithCleanup(QuickActionMenu, {
        componentEnv: { searchModel: { resModel: "hr.applicant" }, model: { root: { resId: 12 } } },
    });
    await animationFrame();
    await click(".o_ai_kit_community_quick_action");
    await animationFrame();
    expect(prepared).toEqual([["hr.applicant", 12]]);
    expect(opened).toEqual([9]);
    expect(asked).toEqual([]);
});

