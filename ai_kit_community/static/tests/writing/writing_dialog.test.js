import { expect, test } from "@odoo/hoot";
import { click, edit } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { assignDialogTestEnv, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { WritingDialog } from "@ai_kit_community/writing/writing_dialog";

defineMailModels();

function mount(props = {}) {
    const inserted = [];
    const calls = [];
    onRpc("generate_text", ({ kwargs }) => {
        const { action, option, text, instruction, res_model, res_id } = kwargs;
        calls.push({ action, option, text, instruction, res_model, res_id });
        return { text: "A **better** text" };
    });
    assignDialogTestEnv();
    return mountWithCleanup(WritingDialog, {
        props: { close: () => inserted.push("closed"), onInsert: (text) => inserted.push(text), ...props },
    }).then(() => ({ inserted, calls }));
}

test("with a selection the quick actions rewrite and replace it", async () => {
    const { inserted, calls } = await mount({ selectedText: "helo wrld", resModel: "res.partner", resId: 7 });
    expect(".o_ai_kit_community_writing_selection").toHaveText("helo wrld");
    expect(".o_ai_kit_community_writing_insert").not.toBeEnabled();
    await click(".o_ai_kit_community_writing_rewrite");
    await animationFrame();
    expect(calls).toEqual([
        { action: "rewrite", option: "", text: "helo wrld", instruction: "", res_model: "res.partner", res_id: 7 },
    ]);
    expect(".o_ai_kit_community_writing_result strong").toHaveText("better");
    expect(".o_ai_kit_community_writing_insert").toHaveText("Replace selection");
    await click(".o_ai_kit_community_writing_insert");
    expect(inserted).toEqual(["A **better** text", "closed"]);
});

test("without a selection the instruction writes new text", async () => {
    const { calls } = await mount();
    expect(".o_ai_kit_community_writing_rewrite").toHaveCount(0);
    expect(".o_ai_kit_community_writing_generate").not.toBeEnabled();
    await click(".o_ai_kit_community_writing_instruction");
    await edit("A thank-you note");
    await animationFrame();
    await click(".o_ai_kit_community_writing_generate");
    await animationFrame();
    expect(calls[0].action).toBe("write");
    expect(calls[0].instruction).toBe("A thank-you note");
    expect(".o_ai_kit_community_writing_insert").toHaveText("Insert");
});
