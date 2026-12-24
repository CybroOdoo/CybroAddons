import { expect, test } from "@odoo/hoot";
import { queryAllTexts } from "@odoo/hoot-dom";
import { mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { ComplianceAction } from "@ai_kit_community/compliance/compliance_action";

defineMailModels();

test("the checklist shows each fact with its state", async () => {
    onRpc("ai.kit.governance", "get_compliance", () => ({
        company: "My Company",
        checks: [
            { key: "masking", label: "Personal data masking", state: "warning", detail: "Off: personal data is sent as it is." },
            { key: "audit", label: "Audit log", state: "ok", detail: "The log is intact." },
            { key: "broken", label: "Something else", state: "danger", detail: "An entry was altered." },
        ],
    }));
    await mountWithCleanup(ComplianceAction, { props: { action: {} } });
    expect(".o_ai_kit_community_compliance_intro").toHaveText(/My Company.*not legal advice/s);
    expect(queryAllTexts(".o_ai_kit_community_check_label")).toEqual([
        "Personal data masking Needs attention",
        "Audit log In order",
        "Something else Problem",
    ]);
    expect(".o_ai_kit_community_check[data-state=warning] i").toHaveClass("text-warning");
    expect(".o_ai_kit_community_check[data-state=ok] i").toHaveClass("text-success");
    expect(".o_ai_kit_community_check[data-state=danger] i").toHaveAttribute("aria-label", "Problem");
});
