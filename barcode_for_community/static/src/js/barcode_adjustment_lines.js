/** @odoo-module */
import { Component, proxy, signal, t, useOnChange, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";

export const truncateText = (text, letterCount = 15) => {
    if (text.length > 2 * letterCount) {
        const firstPart = text.slice(0, letterCount); // First few characters
        const lastPart = text.slice(-letterCount); // Last few characters
        return `${firstPart} ... ${lastPart}`; // Concatenate first, ellipsis, and last part
    } else {
        return text; // If the text is short, return it as-is
    }
};

export class CustomBarcodeAdjustmentLines extends Component {
    static template = "barcode_for_community.BarcodeAdjustmentLines";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        stock: t.object(),
    });
    root = signal.ref();

    setup() {
        this.state = proxy({
            className: "",
        });
        this.actionService = useService("action");
        this.orm = useService("orm");
        this.ui = useService("ui");
        // Flash the card each time its counted quantity changes (not on first render).
        useOnChange(
            () => [this.props.stock.inv_quantity],
            () => {
                this.state.className = "barcode-qty-change";
                setTimeout(() => {
                    this.state.className = "";
                }, 500);
            },
            { initialRun: false }
        );
    }

    get stock() {
        return this.props.stock;
    }

    get quantityInput() {
        return this.root()?.querySelector(".input_for_quantity");
    }

    get modal() {
        return this.root()?.querySelector("#AdjustmentLinesModal");
    }

    /**
     * Function trigger 'barcode-cancel-stock-quantity' bus for removing data from the Barcode product view
     */
    _onclickCancel() {
        this.env.bus.trigger("barcode-cancel-stock-quantity", [this.stock.id]);
    }

    /**
     * While clicking the card toggle its selection and pass the id using bus
     */
    _onSelectCards() {
        this.stock.value = !this.stock.value;
        this.env.bus.trigger("barcode-applying-multi-stock-quantity", {
            id: this.stock.id,
            value: this.stock.value,
        });
    }

    /**
     * Function for invisible the modal
     */
    _onClickDiscardChanges() {
        this.modal.style.display = "none";
        this.quantityInput.value = this.stock.inv_quantity;
        this.is_float = false;
    }

    /**
     * Function for apply button in the modal for changing the quantity of the record
     */
    _onClickApplyChanges(value) {
        this.stock.inv_quantity = value;
        this.orm.write("stock.quant", [this.stock.id], {
            inventory_quantity: Number(value),
        });
        this.modal.style.display = "none";
        this.is_float = false;
    }

    /**
     * Function for increment or decrement the quantity of the record by 1
     */
    _onClickExternalOperation(operation) {
        if (operation === "minus") {
            this.stock.inv_quantity--;
        } else {
            this.stock.inv_quantity++;
        }
        this.orm.write("stock.quant", [this.stock.id], {
            inventory_quantity: this.stock.inv_quantity,
        });
    }

    /**
     * Function for increment or decrement the quantity of the record by 1
     */
    _onClickDialOperation(operation) {
        const input = this.quantityInput;
        if (operation == "add") {
            input.value = Number(input.value) + 1;
        } else {
            input.value = Number(input.value) - 1;
        }
        this.is_float = false;
    }

    /**
     * Function for removing the last value from input value
     */
    _onClickDialRemove() {
        const input = this.quantityInput;
        const value = input.value;
        if (value) {
            if (value.charAt(value.length - 2) == ".") {
                input.value = value.slice(0, -2);
            } else {
                input.value = value.slice(0, -1);
            }
        }
        this.is_float = false;
    }

    /**
     * Function for adding number to value of the input box
     */
    _onclickNumber(number) {
        const input = this.quantityInput;
        if (!this.is_float) {
            input.value = input.value + number;
        } else {
            input.value = Number(input.value) + "." + Number(number);
            this.is_float = false;
        }
    }

    /**
     * Function for applying the decimal value in the quantity
     */
    _onClickDialDecimal() {
        if (this.quantityInput.value.indexOf(".") === -1) {
            this.is_float = true;
        }
    }

    /**
     * Function for opening the wizard
     */
    _onClickOpenWizard(model, id) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: "Product",
            target: "current",
            res_model: model,
            res_id: Number(id),
            views: [[false, "form"]],
        });
    }

    get displayName() {
        return truncateText(this.stock?.product_name || "");
    }

    handleEdit() {
        const modal = this.modal;
        modal.style.display = this.isSmall ? "flex" : "block";
        if (this.isSmall) {
            modal.classList.add("mobile-view");
            modal.querySelector(".input_for_quantity").focus();
        }
    }

    get isSmall() {
        return this.ui?.isSmall ?? false;
    }
}
