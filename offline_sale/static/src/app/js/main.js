import { whenReady } from "@odoo/owl";
import { mountComponent } from "@web/env";
import { OfflineSalesApp } from "@offline_sale/app/js/offline_sale_app";
import { registry } from "@web/core/registry";

// Since this is a standalone app, we don't want standard Odoo backend components
// trying to render and crashing due to missing session/company data.
const mainComponents = registry.category("main_components");
mainComponents.getEntries().forEach(([key]) => mainComponents.remove(key));


function _stripStandardOdooChrome() {
    // Wipe any backend chrome mounted directly on <body> by the standard WebClient.
    const selectors = [
        "body > .o_navbar",
        "body > header.o_navbar",
        "body > nav.o_main_navbar",
        "body > .o_main_navbar",
        "body > .o_action_manager",
        "body > .o_home_menu_background",
        "body > .o_home_menu",
        "body > .database_expiration_panel",
    ];
    document.querySelectorAll(selectors.join(",")).forEach((el) => {
        if (el.id !== "offline_sale_root" && !el.contains(document.getElementById("offline_sale_root"))) {
            el.remove();
        }
    });
    document.body.classList.remove("o_home_menu_background");
}

async function startApp() {
    await whenReady();
    try {
        const rootElement = document.getElementById('offline_sale_root');
        if (rootElement) {
            // mountComponent automatically provisions the env, templates, and starts services
            await mountComponent(OfflineSalesApp, rootElement, {
                name: "Offline Sales"
            });
            // Remove the Initializing spinner if it exists
            const loadingSpinner = rootElement.querySelector('.fa-circle-o-notch');
            if (loadingSpinner) loadingSpinner.parentElement.parentElement.remove();

            // Strip any standard Odoo backend chrome that may have rendered alongside our app.
            _stripStandardOdooChrome();
            // Re-strip on subsequent mutations (the WebClient sometimes finishes mounting later).
            const observer = new MutationObserver(() => _stripStandardOdooChrome());
            observer.observe(document.body, { childList: true, subtree: false });
            // Stop observing after a few seconds — by then the WebClient has finished booting.
            setTimeout(() => observer.disconnect(), 8000);
        }
    } catch {
        const rootElement = document.getElementById('offline_sale_root');
        if (rootElement) {
            rootElement.textContent = "The Offline Sales terminal could not be started. Please reload the page.";
        }
    }
}

startApp();
