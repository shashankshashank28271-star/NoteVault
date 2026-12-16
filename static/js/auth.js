// Browser-side interactions and validation for NoteVault account forms.
// Changes here can affect login, registration, and verification pages.

// CONTROLS: Handles this browser interaction for account pages.
(() => {
    // CONTROLS: Handles this browser interaction for account pages.
    document.querySelectorAll(".password-visibility-toggle").forEach((button) => {
        // CONTROLS: Handles the click event for account pages.
        button.addEventListener("click", () => {
            // CONTROLS: Keeps track of the input.
            const input = button.parentElement.querySelector("input");
            // CONTROLS: Keeps track of the reveal.
            const reveal = input.type === "password";
            input.type = reveal ? "text" : "password";
            button.setAttribute("aria-pressed", String(reveal));
            button.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
            // CONTROLS: Handles this browser interaction for account pages.
            button.querySelectorAll("[data-eye-open]").forEach((icon) => {
                icon.hidden = reveal;
            });
            // CONTROLS: Handles this browser interaction for account pages.
            button.querySelectorAll("[data-eye-closed]").forEach((icon) => {
                icon.hidden = !reveal;
            });
        });
    });

    // CONTROLS: Keeps track of the upload form that collects note metadata.
    const form = document.querySelector("[data-signup-form]");
    if (!form) return;

    // CONTROLS: Keeps track of the password.
    const password = form.querySelector("#signupPassword");
    // CONTROLS: Keeps track of the confirmation.
    const confirmation = form.querySelector("[data-confirm-password]");
    // CONTROLS: Keeps track of the match message.
    const matchMessage = form.querySelector("[data-password-match]");
    // CONTROLS: Keeps track of the error message.
    const errorMessage = form.querySelector("[data-signup-error]");
    // CONTROLS: Keeps track of the special characters.
    const specialCharacters = '!@#$%^&*(),.?":{}|<>_-+=';

    // CONTROLS: Runs the update password checklist handler for account pages.
    const updatePasswordChecklist = () => {
        // CONTROLS: Keeps track of the checks.
        const checks = {
            length: password.value.length >= 8,
            uppercase: /[A-Z]/.test(password.value),
            number: /[0-9]/.test(password.value),
            // CONTROLS: Handles this browser interaction for account pages.
            special: [...password.value].some((character) => specialCharacters.includes(character)),
        };
        // CONTROLS: Handles this browser interaction for account pages.
        Object.entries(checks).forEach(([rule, passes]) => {
            // CONTROLS: Keeps track of the item.
            const item = form.querySelector(`[data-password-rule="${rule}"]`);
            item.classList.toggle("is-valid", passes);
            item.setAttribute("aria-label", `${item.textContent.trim()}${passes ? ", met" : ", not met"}`);
        });

        // CONTROLS: Keeps track of the matches.
        const matches = confirmation.value === password.value;
        matchMessage.textContent = confirmation.value && !matches ? "Passwords do not match." : "";
        matchMessage.classList.toggle("is-invalid", Boolean(confirmation.value) && !matches);
        matchMessage.classList.toggle("is-valid", Boolean(confirmation.value) && matches);
        return Object.values(checks).every(Boolean) && matches;
    };

    password.addEventListener("input", updatePasswordChecklist);
    confirmation.addEventListener("input", updatePasswordChecklist);
    // CONTROLS: Handles the submit event for account pages.
    form.addEventListener("submit", (event) => {
        errorMessage.textContent = "";
        if (!updatePasswordChecklist()) {
            event.preventDefault();
            errorMessage.textContent = "Meet all password requirements and make sure both password fields match.";
            password.focus();
        }
    });
})();
