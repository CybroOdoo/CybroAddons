/** @odoo-module **/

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
