import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const STATE_ICONS = {
    approved: "check_circle",
    rejected: "cancel",
    pending: "schedule",
    waiting: "circle",
    skipped: "remove",
};

const STATE_CLASSES = {
    approved: "text-success",
    rejected: "text-danger",
    pending: "fw-bold",
    waiting: "text-muted",
    skipped: "text-muted",
};

/**
 * One slim line above a document for each approval: where it stands, and what
 * the current user can do about it. It is loaded apart from the form, which never
 * waits for it.
 */
export class ApprovalStatusPanel extends Component {
    static template = "approval_management_community.ApprovalStatusPanel";
    props = useProps({ record: t.object() });

    setup() {
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.approvalStatus = useService("approval_status");
        this.state = proxy({ statuses: [] });
        onWillStart(() => {
            this.load(this.props.record);
        });
        onWillUpdateProps((nextProps) => {
            const { record } = nextProps;
            if (record.id !== this.loadedRecordId || record.resId !== this.loadedResId) {
                this.load(record);
            }
        });
    }

    async load(record) {
        this.loadedRecordId = record.id;
        this.loadedResId = record.resId;
        const statuses = await this.approvalStatus.load(record.resModel, record.resId);
        // another record may have been opened in the meantime
        if (this.loadedRecordId === record.id && this.loadedResId === record.resId) {
            this.state.statuses = statuses;
        }
    }

    getIcon(level) {
        return STATE_ICONS[level.state];
    }

    getClass(level) {
        return STATE_CLASSES[level.state];
    }

    async onClick(status, method) {
        const { record } = this.props;
        if (!(await record.save())) {
            return;
        }
        await this.action.doActionButton({
            type: "object",
            resModel: "approval.management.request",
            name: method,
            resId: status.id,
            onClose: () => record.model.load(),
        });
    }

    onWithdraw(status) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Withdraw"),
            body: _t("Do you want to withdraw this request?"),
            confirmLabel: _t("Withdraw"),
            confirm: () => this.onClick(status, "action_withdraw"),
            cancel: () => {},
        });
    }
}
