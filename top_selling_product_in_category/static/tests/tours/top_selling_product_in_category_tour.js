import { registry } from "@web/core/registry";

const SMALL = ".product_list:has(h2:contains(tspsmall))";
const BIG = ".product_list:has(h2:contains(tspbig))";

registry.category("web_tour.tours").add("top_selling_product_in_category_tour", {
    steps: () => [
        {
            content: "The snippet renders the category with few sold products",
            trigger: `.products_category_wise_snippet ${SMALL}`,
        },
        {
            content: "Its sold products are shown as cards",
            trigger: `${SMALL} .card-title:contains(TSP Small 1)`,
        },
        {
            content: "A category with four products or fewer has no carousel",
            trigger: `${SMALL}:not(:has(.carousel))`,
        },
        {
            content: "A category with more than four products gets a carousel",
            trigger: `${BIG} .carousel .carousel-item.active .card-title:contains(TSP Big 1)`,
        },
        {
            content: "The fifth product sits on the second slide",
            trigger: `${BIG} .carousel-item:not(.active) .card-title:contains(TSP Big 5):not(:visible)`,
        },
        {
            content: "Five products make exactly two slides",
            trigger: `${BIG} .carousel-inner:not(:has(.carousel-item:nth-child(3)))`,
        },
        {
            content: "Unsold and unpublished products are not displayed",
            trigger:
                ".products_category_wise_snippet:not(:has(.card-title:contains(TSP Unsold))):not(:has(.card-title:contains(TSP Unpublished)))",
        },
        {
            content: "Categories without sold products are not displayed",
            trigger: ".products_category_wise_snippet:not(:has(h2:contains(tspunsold)))",
        },
        {
            content: "Click View All on the small category",
            trigger: `${SMALL} a.view-all-button`,
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The shop is filtered on that category",
            trigger: ".o_wsale_products_main_row .oe_product:contains(TSP Small 1)",
        },
        {
            content: "The breadcrumb links back to the snippet page",
            trigger: "a#breadcrumb-link[href='javascript: window.history.back()']:contains(Top-sellers)",
        },
    ],
});
