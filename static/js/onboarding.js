// Profile completion progress and submission feedback for academic onboarding.
document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-profile-onboarding]");
    if (!form) return;

    const roleValue = form.querySelector("[data-profile-role-value]");
    const roleChoices = Array.from(form.querySelectorAll("[data-profile-role-choice]"));
    const roleFields = Array.from(form.querySelectorAll("[data-profile-role-fields]"));
    const roleRequiredFields = Array.from(form.querySelectorAll("[data-profile-role-required]"));
    const branchLabel = form.querySelector("[data-profile-branch-label]");
    const branchHint = form.querySelector("[data-profile-branch-hint]");
    const progress = document.querySelector("[data-profile-progress]");
    const progressFill = document.querySelector("[data-profile-progress-fill]");
    const progressLabel = document.querySelector("[data-profile-progress-label]");
    const progressDetail = document.querySelector("[data-profile-progress-detail]");
    const submitButton = form.querySelector("[data-profile-submit]");
    const submitLabel = form.querySelector("[data-profile-submit-label]");
    const submitStatus = form.querySelector("[data-profile-submit-status]");
    if (!roleValue || !progress || !progressFill || !progressLabel || !progressDetail) return;

    const updateProgress = () => {
        const fields = Array.from(form.querySelectorAll("[data-profile-required]"));
        const completed = fields.filter((field) => {
            const value = field.value.trim();
            return field.name === "full_name" ? value.length > 0 : Boolean(value);
        }).length;
        const total = fields.length;
        const percentage = total ? Math.round((completed / total) * 100) : 0;

        progress.setAttribute("aria-valuenow", String(percentage));
        progress.setAttribute(
            "aria-valuetext",
            `${completed} of ${total} required details complete`
        );
        progressFill.style.width = `${percentage}%`;
        progressLabel.textContent = `${percentage}%`;
        progressDetail.textContent =
            `${completed} of ${total} required details complete`;
    };

    const selectRole = (role) => {
        if (role !== "student" && role !== "teacher") return;
        roleValue.value = role;
        form.dataset.accountRole = role;
        if (branchLabel) {
            branchLabel.textContent = role === "teacher" ? "Department / Branch" : "Branch";
        }
        if (branchHint) {
            branchHint.textContent = branchHint.dataset[`${role}Hint`];
        }
        roleChoices.forEach((choice) => {
            choice.setAttribute(
                "aria-pressed",
                String(choice.dataset.profileRoleChoice === role)
            );
        });
        roleFields.forEach((group) => {
            const visible = group.dataset.profileRoleFields
                .split(/\s+/)
                .includes(role);
            group.hidden = !visible;
            group.querySelectorAll("input, select, textarea").forEach((field) => {
                field.disabled = !visible;
            });
        });
        roleRequiredFields.forEach((field) => {
            const required = field.dataset.profileRoleRequired === role;
            field.required = required;
            field.toggleAttribute("data-profile-required", required);
        });
        updateProgress();
    };

    roleChoices.forEach((choice) => {
        choice.addEventListener("click", () => {
            selectRole(choice.dataset.profileRoleChoice);
        });
    });

    form.querySelectorAll("[data-profile-required]").forEach((field) => {
        field.addEventListener("input", updateProgress);
        field.addEventListener("change", updateProgress);
    });
    roleRequiredFields.forEach((field) => {
        field.addEventListener("input", updateProgress);
        field.addEventListener("change", updateProgress);
    });
    selectRole(roleValue.value || form.dataset.accountRole || "student");

    form.addEventListener("submit", () => {
        if (!form.checkValidity() || !submitButton || !submitLabel) return;

        submitButton.disabled = true;
        submitButton.classList.add("is-loading");
        submitButton.setAttribute("aria-busy", "true");
        submitLabel.textContent = "Saving profile...";
        if (submitStatus) submitStatus.textContent = "Saving your profile securely...";
    });
});
