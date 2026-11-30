/**
 * Offline Sale Boot
 *
 * Registers the service worker for the Offline Sales PWA.
 * Loaded as a <script src> on the standalone offline_sale_index template.
 */
if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
        navigator.serviceWorker
            .register('/offline_sale/sw.js')
            .catch(function () {
                // The terminal keeps working online without the service worker
            });
    });
}
