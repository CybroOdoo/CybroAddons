/* Ask the user to retype the database name before the Delete button works. */
document.addEventListener("DOMContentLoaded", function () {
    "use strict";
    const modalEl = document.querySelector(".o_database_delete");
    if (!modalEl) {
        return;
    }
    const dbNameInput = modalEl.querySelector("#dbname_delete");
    const recheckInput = modalEl.querySelector("#dbname_delete_recheck");
    const startButton = modalEl.querySelector(".o_vad_start");
    const recheckBox = modalEl.querySelector(".o_vad_recheck");
    const nameAlert = modalEl.querySelector(".o_vad_name_alert");
    const blockedButton = modalEl.querySelector(".o_vad_blocked");
    const confirmButton = modalEl.querySelector(".o_vad_confirm");
    if (!dbNameInput || !recheckInput || !startButton || !recheckBox
        || !nameAlert || !blockedButton || !confirmButton) {
        return;
    }

    function setVisible(element, visible) {
        element.classList.toggle("d-none", !visible);
    }

    function checkNames() {
        const same = dbNameInput.value === recheckInput.value;
        setVisible(confirmButton, same);
        setVisible(blockedButton, !same);
        setVisible(nameAlert, !same);
    }

    // Put the confirmation box back to its starting state.
    function resetModal() {
        recheckInput.value = "";
        setVisible(recheckBox, false);
        setVisible(nameAlert, false);
        setVisible(confirmButton, false);
        setVisible(blockedButton, true);
        setVisible(startButton, true);
    }

    startButton.addEventListener("click", function () {
        setVisible(recheckBox, true);
        setVisible(startButton, false);
    });
    dbNameInput.addEventListener("input", checkNames);
    recheckInput.addEventListener("input", checkNames);
    modalEl.addEventListener("show.bs.modal", resetModal);
    modalEl.addEventListener("hidden.bs.modal", resetModal);
});
