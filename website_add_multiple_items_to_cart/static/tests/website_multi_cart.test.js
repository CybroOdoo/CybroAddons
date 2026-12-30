import { afterEach, describe, expect, test } from "@odoo/hoot";
import { animationFrame, click } from "@odoo/hoot-dom";
import { onRpc } from "@web/../tests/web_test_helpers";
import {
    setupInteractionWhiteList,
    startInteractions,
} from "@web/../tests/public/helpers";

setupInteractionWhiteList("website_add_multiple_items_to_cart.WebsiteMultiCart");

describe.current.tags("interaction_dev");

const TEMPLATE = `
    <div class="oe_website_sale">
        <label>
            <input type="checkbox" class="multi_select_toggle"/> Multi-Select Mode
        </label>
        <div class="product_multi_checkbox_wrap d-none">
            <input type="checkbox" class="mycheckbox" value="1"/>
        </div>
        <div class="product_multi_checkbox_wrap d-none">
            <input type="checkbox" class="mycheckbox" value="2"/>
        </div>
        <button type="button" class="confirm_check d-none">Add Selected</button>
        <span class="my_cart_quantity">0</span>
    </div>
`;

// The notification is appended to document.body, so query from there
// instead of the test fixture.
const getNotifications = (selector = "") =>
    document.body.querySelectorAll(`.multi-cart-notification${selector}`);

afterEach(() => {
    getNotifications().forEach((el) => el.remove());
    sessionStorage.removeItem("website_sale_cart_quantity");
});

describe("multi-select toggle", () => {
    test("enabling the toggle shows checkboxes and the button", async () => {
        await startInteractions(TEMPLATE);

        expect(".product_multi_checkbox_wrap.d-none").toHaveCount(2);
        expect(".confirm_check").toHaveClass("d-none");

        await click(".multi_select_toggle");
        await animationFrame();

        expect(".product_multi_checkbox_wrap.d-none").toHaveCount(0);
        expect(".confirm_check").not.toHaveClass("d-none");
    });

    test("disabling the toggle hides elements and unchecks checkboxes", async () => {
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".mycheckbox:first");
        expect(".mycheckbox:first").toBeChecked();

        await click(".multi_select_toggle");
        await animationFrame();

        expect(".product_multi_checkbox_wrap.d-none").toHaveCount(2);
        expect(".confirm_check").toHaveClass("d-none");
        expect(".mycheckbox:checked").toHaveCount(0);
    });
});

describe("add selected to cart", () => {
    test("shows a warning when nothing is selected", async () => {
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".confirm_check");
        await animationFrame();

        const notifications = getNotifications(".alert-warning");
        expect(notifications.length).toBe(1);
        expect(notifications[0].textContent).toInclude(
            "Please select at least one product"
        );
    });

    test("does not call the RPC when nothing is selected", async () => {
        let rpcCalled = false;
        onRpc("/shop/cart/add_multi_product", () => {
            rpcCalled = true;
            return { total_qty: 0, added_qty: 0, failed_products: [] };
        });
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".confirm_check");
        await animationFrame();

        expect(rpcCalled).toBe(false);
    });

    test("calls the RPC with selected ids and updates the cart", async () => {
        onRpc("/shop/cart/add_multi_product", async (request) => {
            const { params } = await request.json();
            expect.step(`rpc:${params.product_ids.join(",")}`);
            return { total_qty: 5, added_qty: 2, failed_products: [] };
        });
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".mycheckbox:first");
        await click(".mycheckbox:last");
        await click(".confirm_check");
        await animationFrame();

        expect.verifySteps(["rpc:1,2"]);
        expect(".my_cart_quantity").toHaveText("5");
        expect(sessionStorage.getItem("website_sale_cart_quantity")).toBe("5");
        expect(".mycheckbox:checked").toHaveCount(0);

        const notifications = getNotifications(".alert-success");
        expect(notifications.length).toBe(1);
        expect(notifications[0].textContent).toInclude("2 product(s) added to cart");
        // Time is not advanced past 1500ms, so the redirect to /shop/cart
        // does not fire during the test.
    });

    test("mentions products that could not be added", async () => {
        onRpc("/shop/cart/add_multi_product", () => ({
            total_qty: 1,
            added_qty: 1,
            failed_products: [2],
        }));
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".mycheckbox:first");
        await click(".confirm_check");
        await animationFrame();

        const notifications = getNotifications(".alert-success");
        expect(notifications.length).toBe(1);
        expect(notifications[0].textContent).toInclude(
            "1 product(s) could not be added."
        );
    });

    test("shows an error and restores the button on an invalid response", async () => {
        onRpc("/shop/cart/add_multi_product", () => ({}));
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".mycheckbox:first");
        await click(".confirm_check");
        await animationFrame();

        const notifications = getNotifications(".alert-danger");
        expect(notifications.length).toBe(1);
        expect(notifications[0].textContent).toInclude("Error adding products to cart");
        expect(".confirm_check").toHaveText("Add Selected");
        expect(".confirm_check").not.toHaveAttribute("disabled");
    });

    test("shows an error and restores the button when the RPC fails", async () => {
        onRpc("/shop/cart/add_multi_product", () => {
            throw new Error("boom");
        });
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".mycheckbox:first");
        await click(".confirm_check");
        await animationFrame();

        expect(getNotifications(".alert-danger").length).toBe(1);
        expect(".confirm_check").toHaveText("Add Selected");
        expect(".confirm_check").not.toHaveAttribute("disabled");
    });

    test("replaces the previous notification instead of stacking", async () => {
        await startInteractions(TEMPLATE);

        await click(".multi_select_toggle");
        await click(".confirm_check");
        await click(".confirm_check");
        await animationFrame();

        expect(getNotifications().length).toBe(1);
    });
});