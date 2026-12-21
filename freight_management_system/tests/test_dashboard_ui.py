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
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestFreightDashboardUi(HttpCase):
    """Smoke test of the Freight Performance dashboard in a real browser.

    Fails on any template or JS error, checks that every panel renders, that a
    KPI tile drives the chart and that a filter shows up as a removable chip.
    """

    def test_dashboard_renders_and_filters(self):
        self.env.ref('base.user_admin').password = 'admin'
        code = """
            const wait = async (sel, ms = 10000) => {
                const end = Date.now() + ms;
                while (Date.now() < end) {
                    const el = document.querySelector(sel);
                    if (el) { return el; }
                    await new Promise((r) => setTimeout(r, 100));
                }
                throw new Error("Not found: " + sel);
            };
            (async () => {
                for (const sel of ['.o_fd_filters', '.o_fd_kpis .o_fd_kpi', '.o_fd_trend .o_fd_bars', '.o_fd_attn',
                                   '.o_fd_stages li', '.o_fd_recv', '.o_fd_cal_grid .o_fd_cal_day']) {
                    await wait(sel);
                }
                if (document.querySelectorAll('.o_fd_kpi').length !== 5) { throw new Error("KPI tiles missing"); }
                const days = document.querySelectorAll('.o_fd_cal_day').length;
                if (days < 28) { throw new Error("Calendar shows " + days + " days"); }
                if (document.querySelectorAll('.o_fd_stages li').length !== 7) { throw new Error("Stage columns missing"); }

                // a KPI tile drives the main chart
                document.querySelectorAll('.o_fd_kpi')[2].click();
                await new Promise((r) => setTimeout(r, 200));
                if (!document.querySelectorAll('.o_fd_kpi')[2].classList.contains('o_selected')) {
                    throw new Error("Metric switch did not apply");
                }
                if (!document.querySelector('.o_fd_trend h3').textContent.includes('Loads')) {
                    throw new Error("Chart title did not follow the tile");
                }

                // open the Mode filter and pick the first mode
                document.querySelectorAll('.o_fd_filter')[0].click();
                (await wait('.o_fd_filter_menu .o_fd_filter_item')).click();
                await wait('.o_fd_chip');
                await wait('.o_fd_filter.o_active');

                // calendar navigation keeps working
                document.querySelector('.o_fd_cal_nav button').click();
                await new Promise((r) => setTimeout(r, 800));
                await wait('.o_fd_cal_day');

                // clear all removes the chip
                document.querySelector('.o_fd_clear_all').click();
                await new Promise((r) => setTimeout(r, 800));
                if (document.querySelector('.o_fd_chip')) { throw new Error("Filter chip not cleared"); }
                console.log('test successful');
            })().catch((e) => console.error(e.message));
        """
        self.browser_js('/odoo/freight', code, ready="!!document.querySelector('.o_fd_card')", login='admin', timeout=90)
