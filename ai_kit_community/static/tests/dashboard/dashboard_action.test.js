import { expect, test } from "@odoo/hoot";
import { click, queryAllTexts } from "@odoo/hoot-dom";
import { animationFrame } from "@odoo/hoot-mock";
import { mockService, mountWithCleanup, onRpc } from "@web/../tests/web_test_helpers";

import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { DashboardAction } from "@ai_kit_community/dashboard/dashboard_action";

defineMailModels();

const LINK = { name: "Waiting for my approval", model: "ai.kit.tool.call", domain: [["state", "=", "pending"]] };

function mine(values = {}) {
    return {
        approvals: 2,
        approvals_link: LINK,
        reviews: 1,
        reviews_link: { name: "Documents to review", model: "ai.kit.extraction", domain: [] },
        requests: 14,
        requests_link: { name: "My usage", model: "ai.kit.usage", domain: [] },
        cost: "$ 0.42",
        budget: false,
        conversations: [{ id: 7, name: "Quarter figures", date: "12/20/2026" }],
        ...values,
    };
}

function team() {
    const link = { name: "Usage", model: "ai.kit.usage", domain: [] };
    return {
        requests: 120,
        requests_link: link,
        users: 4,
        cost: "$ 3.10",
        failure_percent: 2.5,
        failures_link: link,
        seconds: 1.8,
        local_percent: 25,
        chart: { labels: ["20 Dec", "21 Dec"], datasets: [{ label: "Assistant", data: [3, 5] }] },
        top_users: [{ id: 1, name: "Ada", requests: 80 }],
        top_models: [{ id: 3, name: "Mock / Mock Model", requests: 120 }],
        top_assistants: [],
        budgets: [{ id: 5, name: "Company cap", percent: 130, state: "danger", spent: "$ 13.00", amount: "$ 10.00" }],
        actions: { done: 6, pending: 2, rejected: 1, undone: 1, link },
        feedback: { up: 9, down: 2, link },
        channels: { website: 3, telegram: 1, whatsapp: 0, human: 1, link },
    };
}

function dashboard(values = {}) {
    return { period: "30", company: "My Company", disabled: false, mine: mine(), team: false, setup: false, ...values };
}

test("a user only sees what concerns them", async () => {
    onRpc("ai.kit.dashboard", "get_dashboard", () => dashboard());
    await mountWithCleanup(DashboardAction, { props: { action: {} } });
    expect("[data-figure=approvals] .o_ai_kit_community_dashboard_figure").toHaveText("2");
    expect("[data-figure=my_cost] .o_ai_kit_community_dashboard_figure").toHaveText("$ 0.42");
    expect(".o_ai_kit_community_dashboard_conversation_name").toHaveText("Quarter figures");
    expect(".o_ai_kit_community_dashboard_team").toHaveCount(0);
    expect(".o_ai_kit_community_dashboard_issues").toHaveCount(0);
    expect(".o_ai_kit_community_dashboard_first_run").toHaveCount(0);
    expect(".o_ai_kit_community_dashboard_my_budget").toHaveCount(0);
});

test("a figure opens the list behind it and the period reloads the page", async () => {
    const periods = [];
    onRpc("ai.kit.dashboard", "get_dashboard", ({ kwargs }) => {
        periods.push(kwargs.period);
        return dashboard({ period: kwargs.period });
    });
    mockService("action", {
        doAction(action) {
            expect.step(typeof action === "string" ? action : `${action.res_model} ${JSON.stringify(action.domain)}`);
        },
    });
    await mountWithCleanup(DashboardAction, { props: { action: {} } });
    await click("[data-figure=approvals]");
    await click(".o_ai_kit_community_dashboard_read");
    expect.verifySteps([
        'ai.kit.tool.call [["state","=","pending"]]',
        "ai_kit_community.ai_kit_extraction_action_upload",
    ]);
    expect("[data-figure=my_cost]").not.toHaveClass("btn");
    await click("[data-period='7']");
    await animationFrame();
    expect(periods).toEqual(["30", "7"]);
    expect("[data-period='7']").toHaveClass("active");
});

test("a manager also sees the company figures", async () => {
    onRpc("ai.kit.dashboard", "get_dashboard", () =>
        dashboard({ team: team(), mine: mine({ budget: { name: "Per person", percent: 85, state: "warning" } }) })
    );
    await mountWithCleanup(DashboardAction, { props: { action: {} } });
    expect("[data-figure=requests] .o_ai_kit_community_dashboard_figure").toHaveText("120");
    expect("[data-figure=failures] .o_ai_kit_community_dashboard_figure").toHaveText("2.5%");
    expect("[data-figure=seconds] .o_ai_kit_community_dashboard_figure").toHaveText("1.8 s");
    expect(".o_ai_kit_community_dashboard_chart canvas").toHaveCount(1);
    expect(queryAllTexts("[data-top=users] li")).toEqual(["Ada\n80"]);
    expect("[data-top=users] .progress-bar").toHaveStyle({ width: /./ });
    expect("[data-top=assistants]").toHaveText(/Nothing in this period/);
    expect(".o_ai_kit_community_dashboard_budgets .progress-bar").toHaveClass("bg-danger");
    expect(".o_ai_kit_community_dashboard_budgets .progress-bar").toHaveStyle({ width: /./ });
    expect(".o_ai_kit_community_dashboard_my_budget .progress-bar").toHaveClass("bg-warning");
    expect(queryAllTexts(".o_ai_kit_community_dashboard_actions .o_ai_kit_community_dashboard_stat")).toEqual(["6", "2", "1", "1"]);
    expect(".o_ai_kit_community_dashboard_issues").toHaveCount(0);
});

test("an administrator sees what needs fixing and the first steps", async () => {
    onRpc("ai.kit.dashboard", "get_dashboard", () =>
        dashboard({
            disabled: true,
            team: team(),
            setup: {
                issues: [
                    { key: "no_model", state: "danger", label: "No chat model", detail: "Add a key.", action: "ai_kit_community.ai_kit_provider_action", link: false },
                    { key: "sources", state: "warning", label: "Knowledge sources not indexed", detail: "2 sources failed.", action: false, link: { name: "Failed sources", model: "ai.kit.source", domain: [["state", "=", "failed"]] } },
                ],
                first_run: [
                    { key: "provider", label: "Add a key to a provider", done: true, action: "ai_kit_community.ai_kit_provider_action" },
                    { key: "models", label: "Fetch the provider's models", done: false, action: "ai_kit_community.ai_kit_provider_action" },
                ],
            },
        })
    );
    mockService("action", {
        doAction(action) {
            expect.step(typeof action === "string" ? action : action.res_model);
        },
    });
    await mountWithCleanup(DashboardAction, { props: { action: {} } });
    expect(".alert-warning").toHaveText(/turned off/);
    expect("[data-issue=no_model] i").toHaveClass("text-danger");
    expect(".o_ai_kit_community_dashboard_hero button").toHaveCount(6);
    expect("[data-issue=sources] i").toHaveClass("text-warning");
    expect(".o_ai_kit_community_dashboard_first_run li[data-done='1']").toHaveCount(1);
    expect(".o_ai_kit_community_dashboard_first_run li[data-done='0'] button").toHaveText("Fetch the provider's models");
    await click("[data-issue=no_model] button");
    await click("[data-issue=sources] button");
    expect.verifySteps(["ai_kit_community.ai_kit_provider_action", "ai.kit.source"]);
});
