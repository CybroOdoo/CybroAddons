import { patch } from "@web/core/utils/patch";
import { Dropdown } from "@web/core/dropdown/dropdown";

// Clear mouse-driven .focus highlight when the pointer leaves a dropdown menu
// without disturbing keyboard navigation or open child submenus.
patch(Dropdown.prototype, {
    onOpened() {
        super.onOpened(...arguments);
        const menuEl = this.menuRef();
        if (menuEl && !this._textileMenuLeaveCleanup) {
            const onMouseLeave = () => {
                const nav = this.navigation;
                if (
                    !nav ||
                    (nav._options && nav._options.virtualFocus) ||
                    menuEl.querySelector(".o-dropdown.show")
                ) {
                    return;
                }
                const activeTarget = nav.activeItem && nav.activeItem.target;
                if (activeTarget && activeTarget.contains(document.activeElement)) {
                    return;
                }
                nav._setActiveItem(-1);
            };
            menuEl.addEventListener("mouseleave", onMouseLeave);
            this._textileMenuLeaveCleanup = () => {
                menuEl.removeEventListener("mouseleave", onMouseLeave);
            };
        }
    },

    onClosed() {
        if (this._textileMenuLeaveCleanup) {
            this._textileMenuLeaveCleanup();
            this._textileMenuLeaveCleanup = null;
        }
        super.onClosed(...arguments);
    },
});
