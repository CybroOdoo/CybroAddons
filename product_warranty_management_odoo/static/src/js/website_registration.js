/** @odoo-module **/
/**
 * Website Registration Javascript
 * Handles dynamic cascading dropdowns and submission for the warranty claim form.
 */
import { rpc } from "@web/core/network/rpc";

export class WarrantyClaimForm {
    constructor(rootEl) {
        this.rootEl = rootEl;
        this.customerSelect = rootEl.querySelector("#customer_id");
        this.saleOrderSelect = rootEl.querySelector("#sale_order_id");
        this.productSelect = rootEl.querySelector("#products_id");
        this.descriptionInput = rootEl.querySelector("#additional_field");
        this.form = rootEl.querySelector("#form_submit");
        this.errorEl = rootEl.querySelector("#error_message");
        this._errorTimer = null;
    }

    init() {
        if (!this.form || !this.customerSelect || !this.saleOrderSelect || !this.productSelect) {
            return;
        }
        this.customerSelect.addEventListener("change", () => this.onCustomerChange());
        this.saleOrderSelect.addEventListener("change", () => this.onSaleOrderChange());
        this.form.addEventListener("submit", (ev) => this.onSubmit(ev));

        if (this.customerSelect.value) {
            this.onCustomerChange();
        }
    }

    _resetSelect(selectEl, placeholderText, disabled = true) {
        selectEl.replaceChildren();
        const defaultOption = document.createElement("option");
        defaultOption.value = "";
        defaultOption.textContent = placeholderText;
        selectEl.appendChild(defaultOption);
        selectEl.disabled = disabled;
    }

    _showError(message) {
        if (!this.errorEl) {
            return;
        }
        this.errorEl.textContent = message;
        if (this._errorTimer) {
            clearTimeout(this._errorTimer);
        }
        if (message) {
            this._errorTimer = setTimeout(() => {
                this.errorEl.textContent = "";
            }, 10000);
        }
    }

    async onCustomerChange() {
        const selectedCustomerId = this.customerSelect.value;
        this._resetSelect(this.saleOrderSelect, "Select Sale Order", true);
        this._resetSelect(this.productSelect, "Select Product", true);
        if (!selectedCustomerId) {
            return;
        }
        try {
            const result = await rpc("/partner/sale_order", {
                partner_id: parseInt(selectedCustomerId, 10),
            });
            if (result && result.length > 0) {
                this.saleOrderSelect.disabled = false;
                for (const saleOrder of result) {
                    const option = document.createElement("option");
                    option.value = saleOrder.id;
                    option.textContent = saleOrder.name;
                    this.saleOrderSelect.appendChild(option);
                }
            }
        } catch {
            this._showError("Could not load sale orders. Please try again.");
        }
    }

    async onSaleOrderChange() {
        const selectedSaleOrderId = this.saleOrderSelect.value;
        this._resetSelect(this.productSelect, "Select Product", true);
        if (!selectedSaleOrderId) {
            return;
        }
        try {
            const result = await rpc("/partner/sale_order_line", {
                order_id: parseInt(selectedSaleOrderId, 10),
            });
            this.productSelect.replaceChildren();
            if (result && result.length > 0) {
                this.productSelect.disabled = false;
                for (const line of result) {
                    const option = document.createElement("option");
                    option.value = line.product_id[0];
                    option.textContent = line.product_id[1];
                    this.productSelect.appendChild(option);
                }
            } else {
                const option = document.createElement("option");
                option.value = "";
                option.textContent = "No warranty products in this order";
                this.productSelect.appendChild(option);
                this.productSelect.disabled = true;
            }
        } catch {
            this._showError("Could not load products for this order. Please try again.");
        }
    }

    async onSubmit(ev) {
        ev.preventDefault();
        const selectedSaleOrderId = this.saleOrderSelect.value;
        const selectedCustomerId = this.customerSelect.value;
        const selectedProductId = this.productSelect.value;
        const description = this.descriptionInput ? this.descriptionInput.value : "";

        if (!selectedSaleOrderId || !selectedCustomerId || !selectedProductId) {
            this._showError("Please select a customer, sale order, and product.");
            return;
        }

        const saleOrderId = parseInt(selectedSaleOrderId, 10);
        const customerId = parseInt(selectedCustomerId, 10);
        const productId = parseInt(selectedProductId, 10);

        try {
            const count = await rpc("/partner/warranty_claim_count", {
                sale_order_id: saleOrderId,
            });
            if (count > 0) {
                this._showError("A warranty claim for this sale order already exists.");
                return;
            }
            const saleOrderData = await rpc("/read/sale_order", {
                order_id: saleOrderId,
            });
            if (!(saleOrderData && saleOrderData[0] && saleOrderData[0].is_warranty_check === true)) {
                this._showError("Selected sale order does not have warranty available.");
                return;
            }
            const productData = await rpc("/check/selected_product", {
                product_id: productId,
            });
            if (!(productData && productData[0] && productData[0].is_warranty_available === true)) {
                this._showError("Selected product does not have warranty available.");
                return;
            }
            this._showError("");
            const created = await rpc("/create_warranty_claim", {
                sale_order_id: saleOrderId,
                customer_id: customerId,
                product_id: productId,
                description,
            });
            if (created) {
                window.location.href = "/warranty/claim/submit";
            } else {
                this._showError("Could not create warranty claim. Please verify your order details.");
            }
        } catch {
            this._showError("An error occurred while submitting your claim. Please try again.");
        }
    }
}

export function initWarrantyClaimForms() {
    for (const widgetEl of document.querySelectorAll(".warranty-claim-widget")) {
        if (!widgetEl.dataset.warrantyInitialized) {
            widgetEl.dataset.warrantyInitialized = "true";
            new WarrantyClaimForm(widgetEl).init();
        }
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initWarrantyClaimForms);
} else {
    initWarrantyClaimForms();
}
