
(() => {
    const dialog = document.querySelector("dialog");
    const subject = document.getElementById("dialog-subject");
    const closeButton = document.getElementById("close-dialog");

    let invoker = null;

    for (const group of document.querySelectorAll(
        'section[role="group"]'
    )) {
        const button = group.querySelector(".manage");

        button.addEventListener("click", () => {
            invoker = button;
            subject.textContent =
                group.querySelector("h2").textContent.trim();

            dialog.showModal();
            closeButton.focus();
        });
    }

    closeButton.addEventListener("click", () => {
        dialog.close();
    });

    dialog.addEventListener("cancel", (event) => {
        event.preventDefault();
        dialog.close();
    });

    dialog.addEventListener("close", () => {
        const target = document.querySelector("#engineering").closest("section").querySelector(".manage");

        if (target && target.isConnected) {
            target.focus();
        }
    });
})();
