// Profile completion progress and submission feedback for academic onboarding.
document.addEventListener("DOMContentLoaded", () => {
    const form = document.querySelector("[data-profile-onboarding]");
    if (!form) return;

    const fields = Array.from(form.querySelectorAll("[data-profile-required]"));
    const progress = document.querySelector("[data-profile-progress]");
    const progressFill = document.querySelector("[data-profile-progress-fill]");
    const progressLabel = document.querySelector("[data-profile-progress-label]");
    const progressDetail = document.querySelector("[data-profile-progress-detail]");
    const submitButton = form.querySelector("[data-profile-submit]");
    const submitLabel = form.querySelector("[data-profile-submit-label]");
    const submitStatus = form.querySelector("[data-profile-submit-status]");
    if (!fields.length || !progress || !progressFill || !progressLabel || !progressDetail) return;

    const updateProgress = () => {
        const completed = fields.filter((field) => {
            const value = field.value.trim();
            return field.name === "full_name" ? value.length > 0 : Boolean(value);
        }).length;
        const percentage = Math.round((completed / fields.length) * 100);

        progress.setAttribute("aria-valuenow", String(percentage));
        progress.setAttribute(
            "aria-valuetext",
            `${completed} of ${fields.length} required details complete`
        );
        progressFill.style.width = `${percentage}%`;
        progressLabel.textContent = `${percentage}%`;
        progressDetail.textContent =
            `${completed} of ${fields.length} required details complete`;
    };

    fields.forEach((field) => {
        field.addEventListener("input", updateProgress);
        field.addEventListener("change", updateProgress);
    });
    updateProgress();

    form.addEventListener("submit", () => {
        if (!form.checkValidity() || !submitButton || !submitLabel) return;

        submitButton.disabled = true;
        submitButton.classList.add("is-loading");
        submitButton.setAttribute("aria-busy", "true");
        submitLabel.textContent = "Saving profile...";
        if (submitStatus) submitStatus.textContent = "Saving your profile securely...";
    });
});
