import { expect, test } from "@odoo/hoot";
import { click, edit, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { mockService, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { ExtractionReview } from "@ai_kit_community/extraction/extraction_review";
import { ExtractionUpload, REVIEW_TAG } from "@ai_kit_community/extraction/extraction_upload";

defineMailModels();

const column = (name, label, type = "char", extra = {}) => ({ name, label, type, selection: [], relation: false, required: false, hint: "", ...extra });
const cell = (value, confidence = 0.95, note = "") => ({ value, display: value === false ? "" : String(value), confidence, note });
const REVIEW = {
    id: 3,
    name: "bill.pdf",
    state: "extracted",
    error: false,
    template: "Vendor bill",
    creates: "Journal Entry",
    model: "Mock / Small",
    low_confidence: 0.7,
    attachment: false,
    text: "Paper Supplies Ltd INV-044",
    columns: [
        column("ref", "Reference", "char", { required: true }),
        column("invoice_date", "Bill Date", "date"),
        column("amount", "Amount", "float"),
    ],
    cells: { ref: cell("INV-044"), invoice_date: cell("2026-11-20", 0.4), amount: cell(false, 0, "Not found in the document") },
    line_label: "Invoice lines",
    line_columns: [column("name", "Label"), column("price_unit", "Unit Price", "float")],
    lines: [{ name: cell("A4 paper"), price_unit: cell(24.5) }],
    record: false,
};

function mountReview(review = REVIEW) {
    onRpc("ai.kit.extraction", "get_review", () => review);
    return mountWithCleanup(ExtractionReview, { props: { action: { params: { extraction_id: 3 } } } });
}

test("the review shows what was read and what needs a second look", async () => {
    await mountReview();
    expect(".o_ai_kit_community_review_document pre").toHaveText("Paper Supplies Ltd INV-044");
    expect(".o_ai_kit_community_review_notice").toHaveText(/Read by AI.*Nothing is saved until you press Create.*2 value\(s\) need a second look/s);
    expect(queryAllTexts(".o_ai_kit_community_review_field label")).toEqual(["Reference *", "Bill Date", "Amount"]);
    expect(".o_ai_kit_community_review_field[data-field=ref]").not.toHaveClass("o_ai_kit_community_review_check");
    expect(".o_ai_kit_community_review_field[data-field=ref] .badge").toHaveText("95% sure");
    expect(".o_ai_kit_community_review_field[data-field=invoice_date]").toHaveClass("o_ai_kit_community_review_check");
    expect(".o_ai_kit_community_review_field[data-field=invoice_date] .badge").toHaveText("Check · 40% sure");
    expect(".o_ai_kit_community_review_field[data-field=amount] .badge").toHaveText("Not found in the document");
    expect(".o_ai_kit_community_review_lines tbody tr").toHaveCount(1);
    expect(".o_ai_kit_community_review_confirm").toHaveText("Create Journal Entry");
});

test("the record is created from the values as the user left them", async () => {
    const confirmed = [];
    const opened = [];
    onRpc("ai.kit.extraction", "action_confirm", ({ args, kwargs }) => {
        confirmed.push([args[1], kwargs.lines]);
        return { type: "ir.actions.act_window", res_model: "account.move", res_id: 40, views: [[false, "form"]] };
    });
    mockService("action", {
        doAction(action) {
            opened.push(action.res_id);
        },
    });
    await mountReview();
    await click(".o_ai_kit_community_review_field[data-field=amount] input");
    await edit("260");
    await click(".o_ai_kit_community_review_values .btn-link:contains(Add a line)");
    await animationFrame();
    await click(".o_ai_kit_community_review_lines tbody tr:last input:first");
    await edit("Delivery");
    await click(".o_ai_kit_community_review_confirm");
    await animationFrame();
    expect(confirmed).toEqual([[
        { ref: "INV-044", invoice_date: "2026-11-20", amount: 260 },
        [{ name: "A4 paper", price_unit: 24.5 }, { name: "Delivery", price_unit: false }],
    ]]);
    expect(opened).toEqual([40]);
});

test("a refused creation keeps the review open with the reason", async () => {
    onRpc("ai.kit.extraction", "action_confirm", () => {
        throw new Error("Fill in: Reference");
    });
    mockService("action", { doAction() {} });
    await mountReview();
    await click(".o_ai_kit_community_review_confirm");
    await animationFrame();
    expect(".o_ai_kit_community_review_error").toHaveText("Fill in: Reference");
    expect(".o_ai_kit_community_review_confirm").toBeEnabled();
});

test("a document not read yet is read when the review opens", async () => {
    const steps = [];
    onRpc("ai.kit.extraction", "action_extract", () => {
        steps.push("read");
        return REVIEW;
    });
    await mountReview({ ...REVIEW, state: "draft", cells: {}, lines: [] });
    await animationFrame();
    expect(steps).toEqual(["read"]);
    expect(".o_ai_kit_community_review_confirm").toHaveCount(1);
});

test("a finished or failed reading cannot create a record", async () => {
    await mountReview({ ...REVIEW, state: "failed", error: "The model did not return a usable answer." });
    expect(".o_ai_kit_community_review_confirm").toHaveCount(0);
    expect(".o_ai_kit_community_review_values .alert-danger").toHaveText("The model did not return a usable answer.");
    expect(".o_ai_kit_community_review_read").toHaveText("Read the document");
});

test("uploading pasted text opens the review", async () => {
    const uploads = [];
    const actions = [];
    onRpc("ai.kit.extract.template", "get_for_upload", () => [
        { id: 1, name: "Business card", model: "Contact" },
        { id: 2, name: "Vendor bill", model: "Journal Entry" },
    ]);
    onRpc("ai.kit.engine", "get_model_choices", ({ args }) => {
        expect(args).toEqual(["extraction"]);
        return { models: [{ id: 4, name: "Local / Small" }, { id: 7, name: "Cloud / Large" }], default_model_id: 7 };
    });
    onRpc("ai.kit.extraction", "upload", ({ args, kwargs }) => {
        uploads.push([args[0], { name: kwargs.name, data: kwargs.data, text: kwargs.text, model_id: kwargs.model_id }]);
        return 9;
    });
    mockService("action", {
        doAction(action) {
            actions.push([action.tag, action.params]);
        },
    });
    await mountWithCleanup(ExtractionUpload, { props: { action: {} } });
    expect(queryAllTexts(".o_ai_kit_community_upload_template option")).toEqual(["Business card → Contact", "Vendor bill → Journal Entry"]);
    // The picker starts on the configured model, not on the first of the list.
    expect(".o_ai_kit_community_upload_model").toHaveValue("7");
    expect(".o_ai_kit_community_upload_read").not.toBeEnabled();
    await click(".o_ai_kit_community_upload_text");
    await edit("Jane Reader, Northwind Trading");
    await animationFrame();
    await click(".o_ai_kit_community_upload_read");
    await animationFrame();
    expect(uploads).toEqual([[1, { name: false, data: false, text: "Jane Reader, Northwind Trading", model_id: 7 }]]);
    expect(actions).toEqual([[REVIEW_TAG, { extraction_id: 9 }]]);
});
