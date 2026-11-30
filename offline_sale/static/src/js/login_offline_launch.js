/**
 * Offline Sales Login Integration
 *
 * Automatically launches the Offline Sales Terminal in a separate browser
 * window when a user successfully submits their login or TOTP credentials.
 */
(function () {
    // Standard login form
    var loginForm = document.querySelector('form.oe_login_form');
    if (loginForm) {
        loginForm.addEventListener('submit', function () {
            window.open('/offline_sale/ui', 'OfflineSalesTerminal');
        });
    }
    // TOTP two-factor authentication form
    var totpForm = document.querySelector(
        'div.oe_login_form form, form.oe_login_form'
    );
    if (totpForm && document.querySelector('input[name="totp_token"]')) {
        totpForm.addEventListener('submit', function () {
            window.open('/offline_sale/ui', 'OfflineSalesTerminal');
        });
    }
})();
