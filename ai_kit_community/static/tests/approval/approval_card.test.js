import { expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { mountWithCleanup } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { ApprovalCard } from "@ai_kit_community/approval/approval_card";

defineMailModels();

const CALL = {
    id: 7,
    key: "update_record",
    title: "Update Azure Interior",
    risk: "write",
    state: "pending",
    summary: "",
    can_undo: true,
    client_action: false,
    preview: {
        records: [{ id: 3, name: "Azure Interior" }],
        rows: [
            { key: "function", target: "values", label: "Job Position", type: "char", selection: [], editable: true, value: "Director", before: "Buyer", after: "Director" },
            { key: "parent_id", target: "values", label: "Company", type: "many2one", selection: [], editable: false, value: 9, before: "", after: "Deco Addict" },
        ],
    },
};

function mount(call = CALL) {
    const events = [];
    return mountWithCleanup(ApprovalCard, {
        props: {
            call,
            onApprove: (edits) => events.push(["approve", edits]),
            onReject: () => events.push(["reject"]),
            onUndo: () => events.push(["undo"]),
        },
    }).then(() => events);
}

test("a pending action shows what will change and can be approved or rejected", async () => {
    const events = await mount();
    expect(".o_ai_kit_community_card .badge").toHaveText("Needs approval");
    expect(queryAllTexts(".o_ai_kit_community_card_rows tr")).toEqual([
        "Job Position Buyer → Director",
        "Company Deco Addict",
    ]);
    expect(".o_ai_kit_community_card").toHaveText(/You can undo this afterwards/);
    await click(".o_ai_kit_community_approve");
    await click(".o_ai_kit_community_reject");
    expect(events).toEqual([["approve", []], ["reject"]]);
    expect(".o_ai_kit_community_undo").toHaveCount(0);
});

test("values can be adjusted before approving", async () => {
    const events = await mount();
    await click(".o_ai_kit_community_edit");
    await animationFrame();
    expect(".o_ai_kit_community_card_rows input").toHaveCount(1, {
        message: "only simple fields are editable; the relation stays as proposed",
    });
    expect(".o_ai_kit_community_card_rows input").toHaveValue("Director");
    await click(".o_ai_kit_community_card_rows input");
    await edit("Managing Director");
    await click(".o_ai_kit_community_approve");
    expect(events).toEqual([["approve", [{ target: "values", key: "function", value: "Managing Director" }]]]);
});

test("an action that cannot be undone says so", async () => {
    await mount({ ...CALL, key: "delete_records", risk: "destructive", can_undo: false, preview: { rows: [], records: CALL.preview.records } });
    expect(".o_ai_kit_community_card .text-danger").toHaveText("This cannot be undone.");
    expect(".o_ai_kit_community_edit").toHaveCount(0);
});

test("a finished action offers undo only when possible", async () => {
    let events = await mount({ ...CALL, state: "done", summary: "Updated Azure Interior" });
    expect(".o_ai_kit_community_card .badge").toHaveText("Done");
    expect(".o_ai_kit_community_approve").toHaveCount(0);
    await click(".o_ai_kit_community_undo");
    expect(events).toEqual([["undo"]]);
    events = await mount({ ...CALL, id: 8, state: "undone", can_undo: false, summary: "Undone" });
    expect(".o_ai_kit_community_card[data-call-id='8'] .o_ai_kit_community_undo").toHaveCount(0);
});
