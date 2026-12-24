import { expect, test, waitFor } from "@odoo/hoot";
import { click } from "@odoo/hoot-dom";
import { mockService, mountWithCleanup } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { FileModel } from "@web/core/file_viewer/file_model";
import { FileViewer } from "@web/core/file_viewer/file_viewer";

defineMailModels();

function file(values) {
    return Object.assign(new FileModel(), { name: "contract.png", mimetype: "image/png", ...values });
}

test("the attachment viewer hands a file to the assistant and closes", async () => {
    const asked = [];
    mockService("ai_kit_community.assistant", {
        enabled: true,
        askAboutFile(attachment, afterOpen) {
            asked.push([attachment.id, attachment.name]);
            afterOpen();
        },
    });
    await mountWithCleanup(FileViewer, {
        props: { files: [file({ id: 42 })], startIndex: 0, close: () => asked.push("closed") },
    });
    await waitFor(".o-FileViewer");
    expect(".o_ai_kit_community_ask_file").toHaveText("Ask AI");
    await click(".o_ai_kit_community_ask_file");
    expect(asked).toEqual([[42, "contract.png"], "closed"]);
});

test("people without AI Kit get no button", async () => {
    mockService("ai_kit_community.assistant", { enabled: false });
    await mountWithCleanup(FileViewer, { props: { files: [file({ id: 42 })], startIndex: 0 } });
    await waitFor(".o-FileViewer");
    expect(".o_ai_kit_community_ask_file").toHaveCount(0);
    expect(".o-FileViewer-download.o-FileViewer-headerButton").toHaveCount(1, { message: "the viewer itself is unchanged" });
});

test("a file that is not stored yet cannot be asked about", async () => {
    mockService("ai_kit_community.assistant", { enabled: true });
    await mountWithCleanup(FileViewer, { props: { files: [file({ id: undefined })], startIndex: 0 } });
    await waitFor(".o-FileViewer");
    expect(".o_ai_kit_community_ask_file").toHaveCount(0);
});
