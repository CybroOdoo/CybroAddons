/** ***************************************************************************
 *
 *    Cybrosys Technologies Pvt. Ltd.
 *
 *    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
 *    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
 *
 *    You can modify it under the terms of the GNU AFFERO
 *    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
 *
 *    This program is distributed in the hope that it will be useful,
 *    but WITHOUT ANY WARRANTY; without even the implied warranty of
 *    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
 *
 *    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
 *    (AGPL v3) along with this program.
 *    If not, see <http://www.gnu.org/licenses/>.
 *
 *************************************************************************** */
function initWebsitePreloader() {
    const el = document.getElementById("o_website_preloader");
    if (!el) {
        return;
    }

    function hidePreloader() {
        if (el.style.display === "none") {
            return;
        }
        el.classList.add("o_website_preloader_hidden");
        setTimeout(() => {
            el.style.display = "none";
        }, 300);
    }

    if (document.readyState === "complete") {
        hidePreloader();
    } else {
        window.addEventListener("load", hidePreloader);
        window.addEventListener("pageshow", hidePreloader);
        document.addEventListener("DOMContentLoaded", hidePreloader);
    }

    setTimeout(hidePreloader, 5000);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initWebsitePreloader);
} else {
    initWebsitePreloader();
}
