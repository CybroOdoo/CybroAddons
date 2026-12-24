import { Component, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { useLayoutEffect } from "@web/owl2/utils";

/**
 * Ask for records in plain words; the answer lands in the search bar as
 * filters and groupings the user can edit or remove.
 */
export class AiSearchDialog extends Component {
    static template = "ai_kit_community.AiSearchDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        resModel: t.string(),
        searchModel: t.object(),
    });

    inputRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({ question: "", error: "", isLoading: false, models: [], modelId: null });
        onWillStart(async () => {
            try {
                const choices = await this.orm.call("ai.kit.engine", "get_model_choices", ["search"]);
                this.state.models = choices.models;
                this.state.modelId = choices.default_model_id || null;
            } catch {
                this.state.models = [];
            }
        });
        useLayoutEffect(
            () => this.inputRef()?.focus(),
            () => []
        );
    }

    onModelChange(ev) {
        this.state.modelId = Number(ev.target.value) || null;
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.isComposing) {
            ev.preventDefault();
            this.search();
        }
    }

    async search() {
        const question = this.state.question.trim();
        if (!question || this.state.isLoading) {
            return;
        }
        this.state.isLoading = true;
        this.state.error = "";
        let result;
        try {
            const args = this.state.modelId
                ? [this.props.resModel, question, this.state.modelId]
                : [this.props.resModel, question];
            result = await this.orm.call("ai.kit.engine", "nl_search", args);
        } catch (error) {
            this.state.error = error?.data?.message || _t("The search could not be understood. Try other words.");
            return;
        } finally {
            this.state.isLoading = false;
        }
        const searchModel = this.props.searchModel;
        if (result.domain.length) {
            await searchModel.splitAndAddDomain(new Domain(result.domain).toString());
        }
        for (const spec of result.group_by) {
            const [fieldName, interval] = spec.split(":");
            if (fieldName in searchModel.searchViewFields) {
                searchModel.createNewGroupBy(fieldName, { interval });
            }
        }
        this.notification.add(_t("%(count)s records match: %(label)s. Adjust the filters in the search bar.", result), {
            type: "info",
        });
        this.props.close();
    }
}
