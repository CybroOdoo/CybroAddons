/** @odoo-module **/

import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";

export class ReviewNotification extends Interaction {
    static selector = ".order_comment_template";

    dynamicContent = {
        ".star": {
            "t-on-mouseover": this._onMouseoverRating,
            "t-on-mouseout": this._onMouseOutRating,
            "t-on-click": this.onClickStar,
        },
        ".feedback-tags": {
            "t-on-click": this.onClickFeedback,
        },
        ".done": {
            "t-on-click": this.onClickDone,
        },
    };

    /**
     * Highlight stars while hovering.
     */
    _onMouseoverRating(ev) {
        const onStar = parseInt(
            ev.currentTarget.getAttribute("value"),
            10
        );

        const stars = this.el.querySelectorAll(".star");

        stars.forEach((star, index) => {
            if (index < onStar) {
                star.classList.add("hover");
            } else {
                star.classList.remove("hover");
            }
        });
    }

    /**
     * Remove hover style when mouse leaves the star.
     */
    _onMouseOutRating() {
        const stars = this.el.querySelectorAll(".star");

        stars.forEach((star) => {
            star.classList.remove("hover");
        });
    }

    /**
     * Select the clicked star and enable the submit button.
     */
    onClickStar(event) {
        const onStar = parseInt(
            event.currentTarget.getAttribute("value"),
            10
        );

        // Get all stars
        const stars = this.el.querySelectorAll(".star");

        // Select stars up to the clicked star
        stars.forEach((star) => {
            const starValue = parseInt(
                star.getAttribute("value"),
                10
            );

            star.classList.toggle(
                "selected",
                starValue <= onStar
            );
        });

        // Set selected rating value
        const rateValue = this.el.querySelector(
            ".rating-component .star-rate .rate-value"
        );

        if (rateValue) {
            rateValue.value = onStar;
        }

        const tagSets = this.el.querySelectorAll(
            ".feedback-tags [data-tag-set]"
        );

        tagSets.forEach((tagSet) => {
            tagSet.style.display = "none";
        });

        const selectedTagSet = this.el.querySelector(
            `.feedback-tags [data-tag-set="${onStar}"]`
        );

        if (selectedTagSet) {
            selectedTagSet.style.display = "block";
        }

        // Enable Done button
        const doneButton = this.el.querySelector(
            ".button-box .done"
        );

        if (doneButton) {
            doneButton.style.display = "block";
            doneButton.disabled = false;
        }
    }

    /**
     * Select/deselect feedback tags.
     */
    onClickFeedback(ev) {
        const feedbackTag = ev.currentTarget;

        const inputs = this.el.querySelectorAll(
            ".tags-box input"
        );

        let chosenTagsLength = inputs.length + 1;

        if (feedbackTag.classList.contains("chosen")) {
            feedbackTag.classList.remove("chosen");
            chosenTagsLength -= 2;
        } else {
            feedbackTag.classList.add("chosen");

            const doneButton = this.el.querySelector(
                ".button-box .done"
            );

            if (doneButton) {
                doneButton.removeAttribute("disabled");
            }
        }

        if (chosenTagsLength <= 0) {
            const doneButton = this.el.querySelector(
                ".button-box .done"
            );

            if (doneButton) {
                doneButton.setAttribute("disabled", "disabled");
            }
        }
    }

    /**
     * Submit the review form.
     */
    onClickDone(ev) {
        ev.preventDefault();

        const rateValue = this.el.querySelector(".rate-value")?.value;
        const orderId = this.el.querySelector("#order_id")?.value;

        // Validate required fields
        if (!rateValue || !orderId) {
            return;
        }

        // Hide rating component
        const ratingComponent = this.el.querySelector(
            ".rating-component"
        );

        if (ratingComponent) {
            ratingComponent.style.display = "none";
        }

        // Hide feedback tags
        const feedbackTags = this.el.querySelector(
            ".feedback-tags"
        );

        if (feedbackTags) {
            feedbackTags.style.display = "none";
        }

        // Hide button box
        const buttonBox = this.el.querySelector(".button-box");

        if (buttonBox) {
            buttonBox.style.display = "none";
        }

        // Show submitted box
        const submittedBox = this.el.querySelector(
            ".submitted-box"
        );

        if (submittedBox) {
            submittedBox.style.display = "";
        }

        // Show loader
        const loader = this.el.querySelector(
            ".submitted-box .loader"
        );

        if (loader) {
            loader.style.display = "";
        }

        // Submit form
        const form = this.el.querySelector("form");

        if (form) {
            form.submit();
        }
    }
}

registry
    .category("public.interactions")
    .add(
        "all_in_one_website_kit.review_and_rating",
        ReviewNotification
    );
