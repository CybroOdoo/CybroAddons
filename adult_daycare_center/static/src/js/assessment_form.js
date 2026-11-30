/** @odoo-module **/
import publicWidget from "@web/legacy/js/public/public_widget";
publicWidget.registry.AssessmentRequestForm = publicWidget.Widget.extend({
    selector: '#assessment_contactus_form',

    // Bind change events to our specific fields
    events: {
        'change #living_arrangement': '_onLivingArrangementChange',
        'change input[name="experience"]': '_onExperienceChange',
        'change input[name="diet"]': '_onDietChange',
    },

    start: function () {
        // Trigger initial checks on page load
        this._onLivingArrangementChange();
        this._onExperienceChange();
        this._onDietChange();
        return this._super.apply(this, arguments);
    },

    // Handle visibility for Living Arrangement
    _onLivingArrangementChange: function () {
        const livingArrangement = this.el.querySelector('#living_arrangement');
        const livingWithWhomInput = this.el.querySelector('#living_with_whom');
        const relationWithLivingInput = this.el.querySelector('#relation_with_living');
        // If any of the fields are missing on the page, abort safely
        if (!livingArrangement || !livingWithWhomInput || !relationWithLivingInput) {
            return;
        }

        // Get the parent field wrapper so we can hide the label and the input together
        const livingWithWhomField = livingWithWhomInput.closest('.s_website_form_field');
        const relationWithLivingField = relationWithLivingInput.closest('.s_website_form_field');

        if (livingArrangement.value === 'home_alone' || livingArrangement.value === 'alone_single') {
            // Hide fields
            if (livingWithWhomField) livingWithWhomField.style.display = 'none';
            if (relationWithLivingField) relationWithLivingField.style.display = 'none';
            // Remove required flag
            livingWithWhomInput.required = false;
            relationWithLivingInput.required = false;
        } else {
            // Show fields
            if (livingWithWhomField) livingWithWhomField.style.display = 'block';
            if (relationWithLivingField) relationWithLivingField.style.display = 'block';
            // Add required flag back
            livingWithWhomInput.required = true;
            relationWithLivingInput.required = true;
        }
    },

    //Handle visibility for Experience
    _onExperienceChange: function () {
        const expYes = this.el.querySelector('#yes');
        const whereWhenInput = this.el.querySelector('#where_when');

        if (!whereWhenInput || !expYes) return;

        const whereWhenField = whereWhenInput.closest('.s_website_form_field');

        if (expYes.checked) {
            // Show field
            if (whereWhenField) whereWhenField.style.display = 'block';
            whereWhenInput.required = true;
        } else {
            // Hide field
            if (whereWhenField) whereWhenField.style.display = 'none';
            whereWhenInput.required = false;
        }
    },

    // Handle Visibility of Diet Fields
    _onDietChange: function () {
        const dietYes = this.el.querySelector('#dietYes');
        const dietDetailsInput = this.el.querySelector('#diet_detail')

        if (!dietYes || !dietDetailsInput) return

        const dietdetailsfield = dietDetailsInput.closest('.s_website_form_field');

        if (dietYes.checked) {
             // Show field
            if (dietdetailsfield) dietdetailsfield.style.display = 'block'
            dietDetailsInput.required = true
        } else {
            // Hide field
            if (dietdetailsfield) dietdetailsfield.style.display = 'none'
            dietDetailsInput.required = false
        }
    },
});
