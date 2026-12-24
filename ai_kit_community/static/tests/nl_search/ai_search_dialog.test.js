import { expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts, select } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { assignDialogTestEnv, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { AiSearchDialog } from "@ai_kit_community/nl_search/ai_search_dialog";

defineMailModels();

const MODELS = [
    { id: 4, name: "Local / Small" },
    { id: 7, name: "Cloud / Large" },
];

function mount(choices) {
    const calls = [];
    const events = [];
    onRpc("ai.kit.engine", "get_model_choices", ({ args }) => {
        calls.push(["choices", ...args]);
        return choices();
    });
    onRpc("ai.kit.engine", "nl_search", ({ args }) => {
        calls.push(["search", ...args]);
        return { domain: [["name", "ilike", "context"]], group_by: [], label: "Context", count: 1 };
    });
    assignDialogTestEnv();
    const searchModel = {
        searchViewFields: {},
        splitAndAddDomain: (domain) => events.push(domain),
        createNewGroupBy() {},
    };
    return mountWithCleanup(AiSearchDialog, {
        props: { close: () => events.push("closed"), resModel: "res.partner", searchModel },
    }).then(() => ({ calls, events }));
}

async function ask() {
    await click(".o_ai_kit_community_search_input");
    await edit("contacts about context");
    await animationFrame();
    await click(".o_ai_kit_community_search_apply");
    await animationFrame();
}

test("the picker starts on the configured model, not on the first of the list", async () => {
    const { calls, events } = await mount(() => ({ models: MODELS, default_model_id: 7 }));
    expect(queryAllTexts(".o_ai_kit_community_search_model option")).toEqual(["Local / Small", "Cloud / Large"]);
    expect(".o_ai_kit_community_search_model").toHaveValue("7");
    await ask();
    expect(calls).toEqual([
        ["choices", "search"],
        ["search", "res.partner", "contacts about context", 7],
    ]);
    expect(events).toEqual(['[("name", "ilike", "context")]', "closed"]);
});

test("another model can be chosen for one search", async () => {
    const { calls } = await mount(() => ({ models: MODELS, default_model_id: 7 }));
    await click(".o_ai_kit_community_search_model");
    await select("4");
    await ask();
    expect(calls.at(-1)).toEqual(["search", "res.partner", "contacts about context", 4]);
});

test("without a list of models the search uses the configured one", async () => {
    const { calls } = await mount(() => {
        throw new Error("no access");
    });
    expect(".o_ai_kit_community_search_model").toHaveCount(0);
    await ask();
    expect(calls.at(-1)).toEqual(["search", "res.partner", "contacts about context"]);
});
