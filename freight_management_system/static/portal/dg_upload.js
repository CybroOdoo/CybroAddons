/* The customer upload page (/upload/<token>): drag and drop, and a quick check of the file before it is sent.
   The server checks again (by content, size and virus scan): this only saves the customer a round trip. */
(function () {
    "use strict";
    var TYPES = ["application/pdf", "image/jpeg", "image/png"];
    function setup(zone) {
        var input = zone.querySelector("input[type=file]");
        var text = zone.querySelector(".o_dgu_drop_text");
        var error = zone.parentNode.querySelector(".o_dgu_error");
        var original = text.innerHTML;
        function show(message) { error.textContent = message || ""; }
        function check() {
            var file = input.files && input.files[0];
            show("");
            if (!file) { text.innerHTML = original; return; }
            if (file.size > parseInt(input.dataset.max, 10)) {
                input.value = ""; text.innerHTML = original; show("This file is too large (20 MB at most)."); return;
            }
            if (file.type && TYPES.indexOf(file.type) < 0) {
                input.value = ""; text.innerHTML = original; show("Only PDF, JPG or PNG files are accepted."); return;
            }
            text.textContent = file.name;
            zone.classList.add("o_dgu_has_file");
        }
        input.addEventListener("change", check);
        ["dragenter", "dragover"].forEach(function (name) {
            zone.addEventListener(name, function (ev) { ev.preventDefault(); zone.classList.add("o_dgu_over"); });
        });
        ["dragleave", "drop"].forEach(function (name) {
            zone.addEventListener(name, function () { zone.classList.remove("o_dgu_over"); });
        });
        zone.addEventListener("drop", function (ev) {
            ev.preventDefault();
            if (ev.dataTransfer && ev.dataTransfer.files.length) {
                input.files = ev.dataTransfer.files;
                check();
            }
        });
    }
    document.addEventListener("DOMContentLoaded", function () {
        document.querySelectorAll(".o_dgu_drop").forEach(setup);
        var form = document.querySelector(".o_dgu_form");
        if (form) {
            form.addEventListener("submit", function (ev) {
                var any = Array.prototype.some.call(form.querySelectorAll("input[type=file]"), function (i) { return i.files.length; });
                if (!any) {
                    ev.preventDefault();
                    var first = form.querySelector(".o_dgu_error");
                    if (first) { first.textContent = "Choose at least one file to send."; }
                    return;
                }
                var button = form.querySelector(".o_dgu_send");
                button.disabled = true;
                button.textContent = "Sending…";
            });
        }
    });
})();
