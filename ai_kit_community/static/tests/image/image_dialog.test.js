import { expect, test } from "@odoo/hoot";
import { click, edit } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { assignDialogTestEnv, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { ImageDialog } from "@ai_kit_community/image/image_dialog";

defineMailModels();

const IMAGE = { id: 55, src: "/web/image/55?access_token=abc", alt: "AI-generated image: A blue chair" };

function mount(handler) {
    const events = [];
    onRpc("ai.kit.media", "generate_image", handler);
    assignDialogTestEnv();
    return mountWithCleanup(ImageDialog, {
        props: { close: () => events.push("closed"), onInsert: (image) => events.push(image), resModel: "res.partner", resId: 7 },
    }).then(() => events);
}

test("an image is created, shown as AI-generated, then inserted", async () => {
    const calls = [];
    const events = await mount(({ args, kwargs }) => {
        calls.push([args[0], kwargs.res_model, kwargs.res_id]);
        return IMAGE;
    });
    expect(".o_ai_kit_community_image_create").not.toBeEnabled();
    await click(".o_ai_kit_community_image_prompt");
    await edit("A blue chair");
    await animationFrame();
    await click(".o_ai_kit_community_image_create");
    await animationFrame();
    expect(calls).toEqual([["A blue chair", "res.partner", 7]]);
    expect(".o_ai_kit_community_image_preview img").toHaveAttribute("alt", "AI-generated image: A blue chair");
    expect(".o_ai_kit_community_image_preview .badge").toHaveText("AI-generated");
    expect(".o_ai_kit_community_image_create").toHaveText("Try again");
    await click(".o_ai_kit_community_image_insert");
    expect(events).toEqual([IMAGE, "closed"]);
});

test("a refusal is shown and nothing can be inserted", async () => {
    await mount(() => {
        throw new Error("No model is configured for image generation.");
    });
    await click(".o_ai_kit_community_image_prompt");
    await edit("A blue chair");
    await animationFrame();
    await click(".o_ai_kit_community_image_create");
    await animationFrame();
    expect(".o_ai_kit_community_image_error").toHaveText(/No model is configured/);
    expect(".o_ai_kit_community_image_insert").toHaveCount(0);
});
