import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

const PRODUCTS_PER_SLIDE = 4;

export class TopSellingProducts extends Interaction {
    static selector = ".products_category_wise_snippet";

    async willStart() {
        const [products = [], categories = [], currentWebsiteId] = await rpc(
            "/top_products/categories",
            {}
        );
        const isVisible = (record) =>
            !record.website_id || record.website_id[0] === currentWebsiteId;
        const visibleProducts = products
            .filter(isVisible)
            .sort((a, b) => b.sales_count - a.sales_count);

        this.groups = categories
            .filter(isVisible)
            .map((category) => {
                const categoryProducts = visibleProducts.filter(
                    (product) => product.public_categ_ids[0] === category.id
                );
                const slides = [];
                for (let i = 0; i < categoryProducts.length; i += PRODUCTS_PER_SLIDE) {
                    slides.push(categoryProducts.slice(i, i + PRODUCTS_PER_SLIDE));
                }
                return {
                    category,
                    slides,
                    count: categoryProducts.length,
                    carouselId: `tsp_carousel_${category.id}`,
                    url:
                        `/shop/category/${category.name}-${category.id}` +
                        `?breadcrumb=${window.location.pathname}&from_view_all=true`,
                };
            })
            .filter((group) => group.slides.length);
    }

    start() {
        const container = this.el.querySelector("#top_products_carousel");
        if (container) {
            this.renderAt(
                "top_selling_product_in_category.products_category_wise",
                { groups: this.groups },
                container
            );
        }
    }
}

registry
    .category("public.interactions")
    .add("top_selling_products", TopSellingProducts);
