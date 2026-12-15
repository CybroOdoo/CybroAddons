import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import { registry } from "@web/core/registry";

const openRegister = () => [Chrome.startPoS(), Dialog.confirm("Open Register")].flat();
const check = (trigger) => ({ content: `Check ${trigger}`, trigger });
const click = (trigger) => ({ content: `Click ${trigger}`, trigger, run: "click" });
const button = (title) => `.sapphire-sidebar button[title="${title}"]`;

registry.category("web_tour.tours").add("sapphire_layout_tour", {
    steps: () =>
        [
            openRegister(),
            check(".pos.pos-theme-sapphire"),
            check(".product-screen > .sapphire-sidebar"),
            check(".product-screen > .leftpane.sapphire-cart"),
            {
                // The name is checked in the DOM, not for visibility on screen
                content: "Cashier name is added to the product header",
                trigger: ".sapphire-product-header",
                run() {
                    const name = this.anchor.querySelector(".sapphire-cashier-name");
                    if (!name?.textContent.includes("A simple PoS man!")) {
                        throw new Error("Cashier name missing from the product header");
                    }
                },
            },
            check(".category-button.category-simple-button:contains(Sapphire Category)"),
            check("article.sapphire-product-card:contains(Sapphire Product)"),
            click("article.sapphire-product-card:contains(Sapphire Product)"),
            check(".leftpane .orderline:contains(Sapphire Product)"),
            click(".category-button:contains(Sapphire Category)"),
            click('.sapphire-product-header button[title="All categories"]'),
            check("article.sapphire-product-card:contains(Sapphire Product)"),
        ].flat(),
});

registry.category("web_tour.tours").add("sapphire_icons_tour", {
    steps: () =>
        [
            openRegister(),
            {
                content: "Every sidebar icon is drawn",
                trigger: ".sapphire-sidebar",
                run() {
                    const icons = [...document.querySelectorAll(".sapphire-menu-button i")];
                    const broken = icons.filter((icon) => {
                        const glyph = getComputedStyle(icon, "::before").content;
                        return !icon.offsetWidth || ["none", "normal", '""'].includes(glyph);
                    });
                    if (!icons.length || broken.length) {
                        throw new Error(
                            `Icons not rendered: ${broken.map((i) => i.className).join(", ")}`
                        );
                    }
                },
            },
        ].flat(),
});

registry.category("web_tour.tours").add("sapphire_actions_tour", {
    steps: () =>
        [
            openRegister(),
            click(button("Cash In/Out")),
            check(".modal button#btn-confirm"),
            click(".modal button.cancel"),
            click(button("Orders")),
            check(".ticket-screen.sapphire-ticket-screen"),
            Chrome.clickRegister(),
            click(button("Close Session")),
            check(".modal:contains(Closing Register)"),
        ].flat(),
});

registry.category("web_tour.tours").add("sapphire_no_cash_move_tour", {
    steps: () =>
        [
            openRegister(),
            check(button("Orders")),
            {
                content: "Cash In/Out is hidden from a plain cashier",
                trigger: ".sapphire-sidebar",
                run() {
                    if (document.querySelector('.sapphire-sidebar button[title="Cash In/Out"]')) {
                        throw new Error("Cash In/Out should not be shown");
                    }
                },
            },
        ].flat(),
});

registry.category("web_tour.tours").add("sapphire_partner_tour", {
    steps: () =>
        [
            openRegister(),
            click(".product-screen .set-partner"),
            check(".modal .modal-header button#btn-create-cust"),
        ].flat(),
});

registry.category("web_tour.tours").add("sapphire_mobile_tour", {
    steps: () =>
        [
            openRegister(),
            check(".pos.pos-theme-sapphire .sapphire-sidebar"),
            // Present in the page; visibility on screen is not checked
            check(".sapphire-product-header .sapphire-cashier-name:not(:visible), .sapphire-product-header .sapphire-cashier-name:visible"),
            check("article.sapphire-product-card:contains(Sapphire Product)"),
            {
                content: "No horizontal overflow",
                trigger: ".product-screen",
                run() {
                    const screen = document.querySelector(".product-screen");
                    if (screen.scrollWidth > screen.clientWidth + 1) {
                        throw new Error("Product screen overflows horizontally");
                    }
                },
            },
            click(".product-screen .review-button"),
            click(".product-screen .set-partner"),
            check(".modal .modal-footer button:contains(New)"),
            click(".modal .modal-footer button:contains(Discard)"),
            click(button("Orders")),
            check(".ticket-screen.sapphire-ticket-screen"),
        ].flat(),
});