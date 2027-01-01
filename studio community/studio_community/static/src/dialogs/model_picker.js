import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import { StudioIcon } from "../icon/studio_icon";

/** Searches the models of the database and reports the one picked. */
export class ModelPicker extends Component {
    static template = "studio_community.ModelPicker";
    static components = { StudioIcon };
    props = useProps({
        value: t.string().optional(""),
        onSelect: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ search: "", models: [], hasMore: false });
        this.requestId = 0;
        this.load();
    }

    async load() {
        const search = this.state.search.trim();
        const domain = [
            ["transient", "=", false],
            ["abstract", "=", false],
        ];
        if (search) {
            domain.push("|", ["name", "ilike", search], ["model", "ilike", search]);
        }
        const limit = 20;
        const requestId = ++this.requestId;
        const models = await this.orm.searchRead("ir.model", domain, ["name", "model"], {
            limit: limit + 1,
            order: "name",
        });
        if (requestId === this.requestId) {
            this.state.hasMore = models.length > limit;
            this.state.models = models.slice(0, limit);
        }
    }

    onInput(ev) {
        this.state.search = ev.target.value;
        this.load();
    }
}

export class ModelPickerDialog extends Component {
    static template = "studio_community.ModelPickerDialog";
    static components = { Dialog, ModelPicker };
    props = useProps({
        title: t.string(),
        onSelect: t.function(),
        close: t.function(),
    });

    select(model) {
        this.props.close();
        this.props.onSelect(model);
    }
}
