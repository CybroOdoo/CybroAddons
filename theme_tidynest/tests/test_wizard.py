# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo.tests import tagged

from .test_booking import TestTidyNestBooking

# Walks through the five steps of the wizard, checks that every icon on screen
# has an image and sends the booking.
WALK_THROUGH = r"""
// void: the runner must not wait for a script whose page is left.
void (async () => {
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const wait = async (f, n) => { for (let i = 0; i < 150; i++) { const v = f(); if (v) return v; await sleep(100); } throw new Error("timeout at " + n); };
const app = () => document.querySelector("[data-tn-booking]");
const q = (s) => app() && app().querySelector(s);
const blank = [], seen = new Set();
const check = async (step) => {
    await sleep(600);
    for (const el of app().querySelectorAll(".tn-i")) {
        const s = getComputedStyle(el, "::before");
        const cls = [...el.classList].join(".");
        seen.add(cls);
        if (!(s.maskImage || s.webkitMaskImage || "").startsWith("url(")) blank.push(step + ":" + cls);
    }
    console.log("STEP " + step + " icons so far " + seen.size);
};
const next = () => q("[data-next]").click();
await wait(() => q("[data-svc]"), "services");
await check(1);
q("[data-svc]").click(); await sleep(300); next();
await wait(() => q(".tn-bk-counter"), "home");
await check(2);
console.log("EXTRAS " + app().querySelectorAll(".tn-bk-addon").length);
next();
await wait(() => q("[data-date]:not([disabled])"), "dates");
const days = [...app().querySelectorAll("[data-date]:not([disabled])")];
days[days.length - 1].click();
(await wait(() => q("[data-time]:not([disabled])"), "slots")).click();
await check(3); next();
await wait(() => q("#fStreet"), "address");
for (const [id, v] of [["fName", "Test Person"], ["fPhone", "+1 555 0100"], ["fStreet", "1 Test Street"], ["fCity", "Town"], ["fPostcode", "12345"]]) {
    const i = q("#" + id); i.value = v; i.dispatchEvent(new Event("input", { bubbles: true }));
}
await check(4); next();
await wait(() => q(".tn-bk-pay-opt"), "review");
await check(5);
if (blank.length) { console.error("Blank icons: " + [...new Set(blank)].join(" ")); return; }
q("[data-pay]").click(); await sleep(300);
const terms = q(".tn-bk-terms input");
if (!terms.checked) { terms.click(); }
await sleep(300);
// The page leaves for the confirmation once the booking is accepted.
window.addEventListener("beforeunload", () => console.log("test successful"));
next();
await sleep(15000);
console.error("The booking was not sent: " + (q("[data-bk-err]") || {}).textContent);
})().catch((e) => console.error(String(e)));
"""


@tagged('post_install', '-at_install')
class TestTidyNestWizard(TestTidyNestBooking):
    """The booking wizard in a browser, from the service to the booking."""

    # The server side tests of the parent class are not run a second time.
    allow_inherited_tests_method = False

    def test_wizard_books_a_cleaning(self):
        """Test a booking made through the five steps of the wizard."""
        domain = [('partner_id', '=', self.user.partner_id.id),
                  ('tidynest_reference', '!=', False)]
        self.assertFalse(self.env['crm.lead'].search(domain))
        self.browser_js(
            '/booking', WALK_THROUGH,
            ready="!!document.querySelector('[data-tn-booking] [data-svc]')",
            login='tn_customer', timeout=150)
        lead = self.env['crm.lead'].search(domain)
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.tidynest_service_id, self.service)
        self.assertEqual(lead.street, '1 Test Street')
