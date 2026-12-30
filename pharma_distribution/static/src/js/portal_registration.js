import { _t } from "@web/core/l10n/translation";

/**
 * Customer registration portal form: show the expiry date next to each
 * uploaded document and accept future dates only.
 */
function setupRegistrationForm() {
    const form = document.querySelector('form[action*="/pharma/customer/registration/"]');
    if (!form) {
        return;
    }
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    const minDate = tomorrow.toISOString().split("T")[0];

    const dateInputs = form.querySelectorAll('.expiry-input-group input[type="date"]');
    for (const dateInput of dateInputs) {
        dateInput.setAttribute("min", minDate);
        const validate = () => {
            const isPast = Boolean(dateInput.value) && dateInput.value < minDate;
            dateInput.classList.toggle("is-invalid", isPast);
            dateInput.setCustomValidity(
                isPast
                    ? _t("License expiry date must be a future date. Expired or same-day licenses cannot be submitted.")
                    : ""
            );
        };
        dateInput.addEventListener("input", validate);
        dateInput.addEventListener("change", validate);
        validate();
    }

    for (const fileInput of form.querySelectorAll(".file-upload-input")) {
        fileInput.addEventListener("change", () => {
            const target = document.getElementById(fileInput.dataset.expiryTarget);
            if (!target) {
                return;
            }
            const hasFile = fileInput.files.length > 0;
            target.style.display = hasFile ? "block" : "none";
            target.classList.toggle("border-primary", hasFile);
            const dateField = target.querySelector('input[type="date"]');
            if (dateField) {
                dateField.required = hasFile;
                if (hasFile) {
                    dateField.focus();
                }
            }
        });
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setupRegistrationForm);
} else {
    setupRegistrationForm();
}
