import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { useLayoutEffect } from "@web/owl2/utils";

/** Describe a picture, look at the result, then put it in the text. */
export class ImageDialog extends Component {
    static template = "ai_kit_community.ImageDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        onInsert: t.function(),
        resModel: t.string().optional(),
        resId: t.number().optional(),
    });

    inputRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ prompt: "", image: null, error: "", isLoading: false });
        useLayoutEffect(
            () => this.inputRef()?.focus(),
            () => []
        );
    }

    canCreate() {
        return !this.state.isLoading && this.state.prompt.trim().length > 0;
    }

    async create() {
        if (!this.canCreate()) {
            return;
        }
        this.state.isLoading = true;
        this.state.error = "";
        try {
            this.state.image = await this.orm.call("ai.kit.media", "generate_image", [this.state.prompt], {
                res_model: this.props.resModel || false,
                res_id: this.props.resId || false,
            });
        } catch (error) {
            this.state.error = error?.data?.message || _t("The image could not be created.");
        } finally {
            this.state.isLoading = false;
        }
    }

    insert() {
        this.props.onInsert(this.state.image);
        this.props.close();
    }
}
