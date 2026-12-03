(() => {
    document.querySelectorAll(".password-visibility-toggle").forEach((button) => {
        button.addEventListener("click", () => {
            const input = button.parentElement.querySelector("input");
            const reveal = input.type === "password";
            input.type = reveal ? "text" : "password";
            button.setAttribute("aria-pressed", String(reveal));
            button.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
            button.querySelectorAll("[data-eye-open]").forEach((icon) => {
                icon.hidden = reveal;
            });
            button.querySelectorAll("[data-eye-closed]").forEach((icon) => {
                icon.hidden = !reveal;
            });
        });
    });

    const form = document.querySelector("[data-signup-form]");
    if (!form) return;

    const password = form.querySelector("#signupPassword");
    const confirmation = form.querySelector("[data-confirm-password]");
    const matchMessage = form.querySelector("[data-password-match]");
    const errorMessage = form.querySelector("[data-signup-error]");
    const specialCharacters = '!@#$%^&*(),.?":{}|<>_-+=';

    const updatePasswordChecklist = () => {
        const checks = {
            length: password.value.length >= 8,
            uppercase: /[A-Z]/.test(password.value),
            number: /[0-9]/.test(password.value),
            special: [...password.value].some((character) => specialCharacters.includes(character)),
        };
        Object.entries(checks).forEach(([rule, passes]) => {
            const item = form.querySelector(`[data-password-rule="${rule}"]`);
            item.classList.toggle("is-valid", passes);
            item.setAttribute("aria-label", `${item.textContent.trim()}${passes ? ", met" : ", not met"}`);
        });

        const matches = confirmation.value === password.value;
        matchMessage.textContent = confirmation.value && !matches ? "Passwords do not match." : "";
        matchMessage.classList.toggle("is-invalid", Boolean(confirmation.value) && !matches);
        matchMessage.classList.toggle("is-valid", Boolean(confirmation.value) && matches);
        return Object.values(checks).every(Boolean) && matches;
    };

    password.addEventListener("input", updatePasswordChecklist);
    confirmation.addEventListener("input", updatePasswordChecklist);
    form.addEventListener("submit", (event) => {
        errorMessage.textContent = "";
        if (!updatePasswordChecklist()) {
            event.preventDefault();
            errorMessage.textContent = "Meet all password requirements and make sure both password fields match.";
            password.focus();
        }
    });
})();
