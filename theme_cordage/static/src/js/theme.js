/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

class ThemeCordage extends Interaction {
    static selector = '#wrapwrap';

    start() {
        this._initFaqCollapse();
        this._initSmoothScroll();
        this._initFormValidation();
    }

    /**
     * Initializes the custom FAQ collapse animation on the contact page.
     */
    _initFaqCollapse() {
        const faqQuestions = this.el.querySelectorAll('.faq-q');
        faqQuestions.forEach(btn => {
            this.addListener(btn, 'click', () => {
                const answer = btn.nextElementSibling;
                if (answer) {
                    const isOpen = answer.classList.contains('open');
                    // Collapse all first
                    this.el.querySelectorAll('.faq-a').forEach(a => {
                        a.classList.remove('open');
                        a.style.maxHeight = null;
                    });
                    this.el.querySelectorAll('.faq-q').forEach(q => {
                        q.classList.remove('open');
                    });
                    if (!isOpen) {
                        answer.classList.add('open');
                        btn.classList.add('open');
                        answer.style.maxHeight = answer.scrollHeight + "px";
                    }
                }
            });
        });
    }

    /**
     * Setups smooth scrolling behaviors for anchor tags.
     */
    _initSmoothScroll() {
        this.el.querySelectorAll('a[href^="#"]').forEach(anchor => {
            this.addListener(anchor, 'click', (e) => {
                const targetId = anchor.getAttribute('href');
                if (targetId === '#') return;
                const targetElement = document.querySelector(targetId);
                if (targetElement) {
                    e.preventDefault();
                    targetElement.scrollIntoView({
                        behavior: 'smooth'
                    });
                }
            });
        });
    }

    /**
     * Adds native constraint validation feedback before Odoo/custom actions run.
     */
    _initFormValidation() {
        const validateForm = (form) => {
            if (!form || form.checkValidity()) {
                form?.classList.remove('cordage-form-invalid');
                return true;
            }
            form.classList.add('cordage-form-invalid');
            form.reportValidity();
            return false;
        };
        this.el.querySelectorAll('form.cordage-validated-form, .s_website_form form').forEach(form => {
            this.addListener(form, 'submit', (ev) => {
                if (!validateForm(form)) {
                    ev.preventDefault();
                    ev.stopPropagation();
                }
            }, { capture: true });
        });
        this.el.querySelectorAll('.s_website_form_send').forEach(button => {
            this.addListener(button, 'click', (ev) => {
                const form = button.closest('form');
                if (!validateForm(form)) {
                    ev.preventDefault();
                    ev.stopPropagation();
                }
            }, { capture: true });
        });
        this.el.querySelectorAll('.js_subscribe_btn').forEach(button => {
            this.addListener(button, 'click', (ev) => {
                const wrapper = button.closest('.js_subscribe_wrap');
                const input = wrapper?.querySelector('.js_subscribe_value');
                if (input && !input.checkValidity()) {
                    input.classList.add('cordage-input-invalid');
                    input.reportValidity();
                    ev.preventDefault();
                    ev.stopPropagation();
                }
            }, { capture: true });
        });
        this.el.querySelectorAll('input, select, textarea').forEach(field => {
            this.addListener(field, 'input', () => {
                field.classList.remove('cordage-input-invalid');
                field.closest('form')?.classList.remove('cordage-form-invalid');
            });
        });
    }
}

registry.category("public.interactions").add("theme_cordage.theme", ThemeCordage);
