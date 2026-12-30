import { _t } from "@web/core/l10n/translation";
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

export class WebsiteMultiCart extends Interaction {
    static selector = ".oe_website_sale";

    dynamicContent = {
        ".confirm_check": {
            "t-on-click": this.locked(this._onClickCartQuantity),
        },
        ".multi_select_toggle": {
            "t-on-change": this._onToggleMultiSelect,
        },
    };

    /**
     * Show/hide the per-product checkboxes and the "Add Selected" button
     * based on the Multi-Select Mode switch.
     * @param {Event} ev - Change event from the toggle checkbox
     */
    _onToggleMultiSelect(ev) {
        const isEnabled = ev.target.checked;
        const wraps = this.el.querySelectorAll(".product_multi_checkbox_wrap");
        const button = this.el.querySelector(".confirm_check");

        wraps.forEach((wrap) => {
            wrap.classList.toggle("d-none", !isEnabled);
        });
        if (button) {
            button.classList.toggle("d-none", !isEnabled);
        }

        if (!isEnabled) {
            this.el.querySelectorAll(".mycheckbox").forEach((cb) => {
                cb.checked = false;
            });
        }
    }

    /**
     * Add selected products to cart when button is clicked
     * @param {Event} ev - Click event
     */
    async _onClickCartQuantity(ev) {
        ev.preventDefault();

        const selectedProducts = [];
        const checkBoxes = this.el.querySelectorAll(".mycheckbox");

        checkBoxes.forEach((item) => {
            if (item.checked) {
                selectedProducts.push(item.value);
            }
        });

        if (selectedProducts.length === 0) {
            this._showNotification(_t("Please select at least one product"), "warning");
            return;
        }

        const button = ev.currentTarget;
        const originalContent = button.innerHTML;
        button.disabled = true;
        button.replaceChildren();
        const spinner = document.createElement("i");
        spinner.className = "fa fa-spinner fa-spin me-1";
        button.appendChild(spinner);
        button.appendChild(document.createTextNode(_t("Adding...")));

        try {
            const response = await this.waitFor(
                rpc("/shop/cart/add_multi_product", { product_ids: selectedProducts })
            );

            if (response && response.total_qty !== undefined) {
                const totalQty = response.total_qty;
                sessionStorage.setItem("website_sale_cart_quantity", totalQty);

                const cartQuantityElement = document.querySelector(".my_cart_quantity");
                if (cartQuantityElement) {
                    cartQuantityElement.textContent = totalQty;
                }

                checkBoxes.forEach((item) => {
                    item.checked = false;
                });

                let message = _t("%s product(s) added to cart", response.added_qty);
                if (response.failed_products && response.failed_products.length > 0) {
                    message += `. ` + _t("%s product(s) could not be added.", response.failed_products.length);
                }
                this._showNotification(message, "success");

                this.waitForTimeout(() => {
                    window.location.href = "/shop/cart";
                }, 1500);

            } else {
                this._showNotification(_t("Error adding products to cart"), "danger");
                button.disabled = false;
                button.innerHTML = originalContent;
            }
        } catch (error) {
            this._showNotification(
                _t("Error adding products to cart: %s", error.message),
                "danger"
            );
            button.disabled = false;
            button.innerHTML = originalContent;
        }
    }

    /**
     * Show notification to user using DOM methods (safe from XSS)
     * @param {string} message - Message to display
     * @param {string} type - Bootstrap alert type (success, warning, danger, info)
     */
    _showNotification(message, type) {
        const existingNotifications = document.querySelectorAll(".multi-cart-notification");
        existingNotifications.forEach((notif) => notif.remove());

        const notification = document.createElement("div");
        notification.className = `alert alert-${type} alert-dismissible fade show multi-cart-notification`;

        const textSpan = document.createElement("span");
        textSpan.textContent = message;
        notification.appendChild(textSpan);

        const closeButton = document.createElement("button");
        closeButton.type = "button";
        closeButton.className = "btn-close";
        closeButton.setAttribute("data-bs-dismiss", "alert");
        closeButton.setAttribute("aria-label", _t("Close"));
        notification.appendChild(closeButton);

        this.insert(notification, document.body, "beforeend");

        this.waitForTimeout(() => {
            if (notification && notification.parentNode) {
                notification.remove();
            }
        }, 5000);
    }
}

registry
    .category("public.interactions")
    .add("website_add_multiple_items_to_cart.WebsiteMultiCart", WebsiteMultiCart);