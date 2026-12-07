/**
 * Action row of the Aivy contact form. It replaces the core "Action" select,
 * which deletes the form fields and renders the default ones of the chosen
 * model: here only the model and the names of the fields change, so the form
 * stays the same whether it sends an email or creates a lead.
 */
import { BaseOptionComponent } from "@html_builder/core/base_option_component";
import { BuilderAction } from "@html_builder/core/builder_action";
import { useDomState } from "@html_builder/core/utils";
import { registry } from "@web/core/registry";
import { getModelName } from "@website/builder/plugins/form/utils";

const EMAIL_MODEL = "mail.mail";
const LEAD_MODEL = "crm.lead";

// The hidden field holding the title of the record.
const TITLE_FIELDS = { [EMAIL_MODEL]: "subject", [LEAD_MODEL]: "name" };

export class AivyContactFormOption extends BaseOptionComponent {
    static id = "aivy_contact_form_option";
    static template = "theme_aivy.ContactFormOption";
    static dependencies = ["websiteFormOption"];

    setup() {
        super.setup();
        const { fetchModels } = this.dependencies.websiteFormOption;
        this.state = useDomState(async (el) => {
            const models = await fetchModels(el);
            return {
                actions: models.filter((model) =>
                    [EMAIL_MODEL, LEAD_MODEL].includes(model.model)
                ),
            };
        });
    }
}

export class AivyContactFormAction extends BuilderAction {
    static id = "aivyContactFormAction";
    static dependencies = ["websiteFormOption"];

    isApplied({ editingElement: formEl, value: model }) {
        return getModelName(formEl) === model;
    }

    apply({ editingElement: formEl, value: model }) {
        if (getModelName(formEl) === model) {
            return;
        }
        const toLead = model === LEAD_MODEL;
        const titleName = TITLE_FIELDS[model];
        const titleEl = formEl.querySelector(
            `.s_website_form_dnone [name="${TITLE_FIELDS[getModelName(formEl)]}"]`
        );
        if (titleEl) {
            titleEl.name = titleName;
        }
        // Lead fields are marked on their wrapper: in the email mode they are
        // custom fields, which the builder names after their editable label.
        const seenFields = new Set();
        for (const fieldEl of formEl.querySelectorAll("[data-aivy-lead-field]")) {
            const leadField = fieldEl.dataset.aivyLeadField;
            // A duplicated field keeps the marker but stays a custom field.
            if (seenFields.has(leadField)) {
                continue;
            }
            seenFields.add(leadField);
            fieldEl.classList.toggle("s_website_form_custom", !toLead);
            const label = fieldEl.querySelector(".s_website_form_label_content").textContent;
            fieldEl.querySelector(".s_website_form_input").name = toLead ? leadField : label;
        }
        // The hidden presets belong to the previous model (recipient, sales
        // team, salesperson): sent to the new one, they would end up as text in
        // the message. The recipient is kept for when the email comes back.
        const recipient = formEl.querySelector("[name='email_to']")?.value;
        for (const fieldEl of formEl.querySelectorAll(".s_website_form_dnone")) {
            if (!fieldEl.querySelector(`[name="${titleName}"]`)) {
                fieldEl.remove();
            }
        }
        const { addHiddenField } = this.dependencies.websiteFormOption;
        if (toLead) {
            if (recipient) {
                formEl.dataset.aivyRecipient = recipient;
            }
        } else {
            addHiddenField(formEl, formEl.dataset.aivyRecipient || "", "email_to");
            delete formEl.dataset.aivyRecipient;
        }
        formEl.dataset.model_name = model;
    }
}

registry.category("website-options").add(AivyContactFormOption.id, AivyContactFormOption);
