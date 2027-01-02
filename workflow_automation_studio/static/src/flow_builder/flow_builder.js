import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useRecordObserver } from "@web/model/relational_model/utils";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

import { Component, proxy, useProps } from "@odoo/owl";

const AUTOMATION_MODEL = "base.automation";
const STEP_MODEL = "workflow.studio.step";

/** Step types offered by the "+" menus, in menu order. */
const STEP_TYPES = [
    { type: "action", icon: "play_arrow", label: _t("Action") },
    { type: "condition", icon: "account_tree", label: _t("If / Else") },
    { type: "switch", icon: "format_list_bulleted", label: _t("Switch") },
    { type: "delay", icon: "schedule", label: _t("Delay") },
    { type: "wait", icon: "hourglass_empty", label: _t("Wait Until") },
    { type: "loop", icon: "refresh", label: _t("Loop") },
    { type: "search", icon: "search", label: _t("Find Records") },
    { type: "try", icon: "security", label: _t("Try / Catch") },
    { type: "call", icon: "open_in_new", label: _t("Call Workflow") },
    { type: "stop", icon: "stop", label: _t("Stop") },
];
const STEP_TYPE_INFO = Object.fromEntries(STEP_TYPES.map((info) => [info.type, info]));

/** Steps that pause a run: not allowed in branches that run all at once. */
const PAUSING_TYPES = new Set(["delay", "wait"]);
const NESTED_BRANCHES = new Set(["body", "try"]);

/** Preview statuses: icon and card modifier. */
const PREVIEW_STATUS = {
    ok: { icon: "check_circle", className: "o_workflow_studio_preview_ok" },
    error: { icon: "error", className: "o_workflow_studio_preview_error" },
    wait: { icon: "hourglass_empty", className: "o_workflow_studio_preview_wait" },
    stop: { icon: "stop", className: "o_workflow_studio_preview_stop" },
};

/**
 * Vertical, automatically laid-out editor of the steps of a workflow.
 *
 * The workflow is drawn top to bottom from the server-side tree returned by
 * `workflow_get_tree`; container steps show their branches side by side. Each
 * change is saved right away through dedicated model methods, then the tree is
 * reloaded, so the server stays the single source of truth.
 */
export class FlowBuilder extends Component {
    static template = "workflow_automation_studio.FlowBuilder";
    static components = { Dropdown, DropdownItem };
    props = useProps({ ...standardWidgetProps });

    stepTypes = STEP_TYPES;
    rootLocation = { parentId: false, branch: false, caseId: false, isNested: false };

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.actionService = useService("action");
        this.state = proxy({ tree: null, preview: null });
        // Reload the steps when the form shows another workflow, or when a
        // new workflow gets saved; other changes of the record are ignored.
        this.loadedResId = undefined;
        useRecordObserver((record) => {
            const resId = record.isNew ? false : record.resId;
            if (resId !== this.loadedResId) {
                this.loadedResId = resId;
                this.state.preview = null;
                return this.loadTree(record);
            }
        });
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------

    async loadTree(record) {
        if (record.isNew || !record.resId) {
            this.state.tree = null;
            return;
        }
        this.state.tree = await this.orm.call(AUTOMATION_MODEL, "workflow_get_tree", [[record.resId]]);
    }

    /** Reload the tree and the form record after a change made on the server. */
    async refresh() {
        this.state.preview = null;
        await this.props.record.load();
        await this.loadTree(this.props.record);
    }

    /**
     * Save the workflow before changing its steps, which are stored directly.
     *
     * @returns {Promise<boolean>} whether the workflow is saved
     */
    async ensureSaved() {
        const record = this.props.record;
        if (record.isNew || (await record.isDirty())) {
            return record.save();
        }
        return true;
    }

    // ------------------------------------------------------------------
    // Display helpers
    // ------------------------------------------------------------------

    typeInfo(type) {
        return STEP_TYPE_INFO[type];
    }

    triggerLabel() {
        const { data, fields } = this.props.record;
        if (data.workflow_call_only) {
            return _t("Called by other workflows");
        }
        const option = fields.trigger.selection.find(([value]) => value === data.trigger);
        return option ? option[1] : _t("No trigger selected");
    }

    canAdd(type, location) {
        return !(location.isNested && PAUSING_TYPES.has(type));
    }

    branchLocation(step, branch, location) {
        return {
            parentId: step.id,
            branch: branch.branch,
            caseId: branch.case_id,
            modelId: branch.model_id,
            isNested: location.isNested || NESTED_BRANCHES.has(branch.branch),
        };
    }

    branchEndsWithStop(branch) {
        return branch.steps.at(-1)?.type === "stop";
    }

    previewResult(step) {
        return this.state.preview?.byStep[step.id];
    }

    previewStatus(result) {
        return PREVIEW_STATUS[result.status] || PREVIEW_STATUS.ok;
    }

    cardClass(step) {
        const classes = [`o_workflow_studio_card_${step.type}`];
        if (this.state.preview) {
            const result = this.previewResult(step);
            classes.push(result ? this.previewStatus(result).className : "o_workflow_studio_preview_skipped");
        }
        return classes.join(" ");
    }

    // ------------------------------------------------------------------
    // Step edition
    // ------------------------------------------------------------------

    async addStep(type, location, index) {
        if (!(await this.ensureSaved())) {
            return;
        }
        const workflowId = this.props.record.resId;
        const position = {
            parent_id: location.parentId || false,
            branch: location.branch || false,
            case_id: location.caseId || false,
            index,
        };
        if (type === "stop") {
            await this.orm.call(AUTOMATION_MODEL, "workflow_add_step", [[workflowId], "stop"], position);
            return this.refresh();
        }
        if (type === "action") {
            this.dialog.add(FormViewDialog, {
                resModel: "ir.actions.server",
                title: _t("New Action"),
                context: {
                    default_model_id: location.modelId || this.state.tree.model_id,
                    default_usage: "workflow_studio",
                    default_workflow_automation_id: workflowId,
                    is_modal: true,
                },
                onRecordSaved: async (actionRecord) => {
                    await this.orm.call(AUTOMATION_MODEL, "workflow_add_step", [[workflowId], "action"], {
                        ...position,
                        action_id: actionRecord.resId,
                    });
                    await this.refresh();
                },
            });
            return;
        }
        this.dialog.add(FormViewDialog, {
            resModel: STEP_MODEL,
            title: STEP_TYPE_INFO[type].label.toString(),
            context: {
                default_automation_id: workflowId,
                default_step_type: type,
                default_parent_id: position.parent_id,
                default_branch: position.branch,
                default_case_id: position.case_id,
            },
            onRecordSaved: async (stepRecord) => {
                await this.orm.call(STEP_MODEL, "workflow_move_to", [[stepRecord.resId], index]);
                await this.refresh();
            },
        });
    }

    async editStep(step) {
        if (step.type === "stop" || !(await this.ensureSaved())) {
            return;
        }
        const isAction = step.type === "action" && step.action_id;
        this.dialog.add(FormViewDialog, {
            resModel: isAction ? "ir.actions.server" : STEP_MODEL,
            resId: isAction ? step.action_id : step.id,
            title: step.title,
            context: isAction ? { is_modal: true } : {},
            onRecordSaved: () => this.refresh(),
        });
    }

    deleteStep(step) {
        const body = step.branches.length
            ? _t("Delete this step and every step inside it?")
            : _t("Delete this step?");
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete Step"),
            body,
            confirmLabel: _t("Delete"),
            confirmClass: "btn-danger",
            confirm: async () => {
                await this.orm.unlink(STEP_MODEL, [step.id]);
                await this.refresh();
            },
            cancel: () => {},
        });
    }

    async moveStep(step, offset) {
        if (!(await this.ensureSaved())) {
            return;
        }
        await this.orm.call(STEP_MODEL, "workflow_move", [[step.id], offset]);
        await this.refresh();
    }

    // ------------------------------------------------------------------
    // Testing
    // ------------------------------------------------------------------

    /**
     * Ask the user to pick one record of the workflow model.
     *
     * @param {string} title
     * @param {(resId: number) => any} onSelected
     */
    selectRecord(title, onSelected) {
        this.dialog.add(SelectCreateDialog, {
            resModel: this.state.tree.model,
            title,
            multiSelect: false,
            noCreate: true,
            onSelected: ([resId]) => onSelected(resId),
        });
    }

    async previewPath() {
        if (!(await this.ensureSaved())) {
            return;
        }
        this.selectRecord(_t("Preview the path of a record"), async (resId) => {
            const result = await this.orm.call(AUTOMATION_MODEL, "workflow_simulate", [
                [this.props.record.resId],
                resId,
            ]);
            this.state.preview = {
                recordName: result.record_name,
                byStep: Object.fromEntries(result.path.map((entry) => [entry.step_id, entry])),
            };
        });
    }

    clearPreview() {
        this.state.preview = null;
    }

    async exportWorkflow() {
        if (!(await this.ensureSaved())) {
            return;
        }
        const action = await this.orm.call(AUTOMATION_MODEL, "action_workflow_export", [
            [this.props.record.resId],
        ]);
        await this.actionService.doAction(action);
    }

    async runOnRecord() {
        if (!(await this.ensureSaved())) {
            return;
        }
        this.selectRecord(_t("Run the workflow on a record"), (resId) => {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Run the Workflow"),
                body: _t(
                    "The workflow will run for real on the selected record: its actions will be executed and cannot be undone."
                ),
                confirmLabel: _t("Run"),
                confirm: async () => {
                    const runId = await this.orm.call(AUTOMATION_MODEL, "workflow_run_on_record", [
                        [this.props.record.resId],
                        resId,
                    ]);
                    await this.props.record.load();
                    if (runId) {
                        await this.actionService.doAction({
                            type: "ir.actions.act_window",
                            name: _t("Workflow Run"),
                            res_model: "workflow.studio.run",
                            res_id: runId,
                            views: [[false, "form"]],
                            target: "new",
                        });
                    }
                },
                cancel: () => {},
            });
        });
    }
}

export const flowBuilderWidget = {
    component: FlowBuilder,
};

registry.category("view_widgets").add("workflow_studio_flow_builder", flowBuilderWidget);
