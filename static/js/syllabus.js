document.addEventListener("DOMContentLoaded", () => {
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    document.querySelectorAll("[data-syllabus-counter]").forEach((counter) => {
        const target = Number(counter.dataset.syllabusCounter);
        if (!Number.isFinite(target)) return;
        if (reducedMotion) {
            counter.textContent = String(target);
            return;
        }

        const startedAt = performance.now();
        const duration = 650;
        const animate = (now) => {
            const progress = Math.min((now - startedAt) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            counter.textContent = String(Math.round(target * eased));
            if (progress < 1) window.requestAnimationFrame(animate);
        };
        window.requestAnimationFrame(animate);
    });

    document.querySelectorAll("[data-module-select]").forEach((moduleButton) => {
        moduleButton.addEventListener("click", () => {
            document.querySelectorAll("[data-module-select]").forEach((button) => {
                const selected = button === moduleButton;
                button.setAttribute("aria-pressed", String(selected));
                button.closest(".tracker-module-card").classList.toggle("is-selected", selected);
            });
        });
    });

    document.querySelectorAll("[data-syllabus-completion]").forEach((checkbox) => {
        checkbox.addEventListener("change", async () => {
            const requestedState = checkbox.checked;
            const previousState = !requestedState;
            const control = checkbox.closest(".syllabus-completion-control");
            const status = control.querySelector(".syllabus-completion-status");
            const card = checkbox.closest(".syllabus-module-accordion");

            checkbox.disabled = true;
            status.textContent = "Saving progress...";
            status.dataset.state = "saving";

            try {
                const response = await fetch("/syllabus/toggle", {
                    method: "POST",
                    headers: {
                        Accept: "application/json",
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        subject_code: checkbox.dataset.subjectCode,
                        module_number: checkbox.dataset.moduleNumber,
                        completed: requestedState,
                    }),
                });
                const result = await response.json().catch(() => ({}));
                if (
                    !response.ok ||
                    result.success !== true ||
                    typeof result.completed !== "boolean"
                ) {
                    throw new Error(result.error || "Could not save your module progress.");
                }

                checkbox.checked = result.completed;
                control.classList.toggle("is-completed", result.completed);
                control.querySelector(".syllabus-completion-label").textContent =
                    result.completed ? "Completed" : "Mark complete";
                card.querySelector("[data-module-complete-indicator]").hidden =
                    !result.completed;
                status.textContent = result.completed
                    ? "Progress saved."
                    : "Completion removed.";
                status.dataset.state = "saved";

                if (previousState !== result.completed) {
                    updateCompletedTotal(result.completed ? 1 : -1);
                    updateSubjectProgress(
                        checkbox.dataset.subjectCode,
                        result.completed ? 1 : -1
                    );
                }
            } catch (error) {
                checkbox.checked = previousState;
                control.classList.toggle("is-completed", previousState);
                control.querySelector(".syllabus-completion-label").textContent =
                    previousState ? "Completed" : "Mark complete";
                card.querySelector("[data-module-complete-indicator]").hidden =
                    !previousState;
                status.textContent = error.message || "Could not save your module progress.";
                status.dataset.state = "error";
            } finally {
                checkbox.disabled = false;
            }
        });
    });

    function updateCompletedTotal(change) {
        const total = document.querySelector("[data-syllabus-completed-total]");
        if (!total) return;
        total.textContent = String(Math.max(0, Number(total.textContent) + change));
    }

    function updateSubjectProgress(subjectCode, change) {
        document.querySelectorAll("[data-subject-progress]").forEach((panel) => {
            if (panel.dataset.subjectCode !== subjectCode) return;

            const total = Number(panel.dataset.total);
            const completed = Math.min(
                total,
                Math.max(0, Number(panel.dataset.completed) + change)
            );
            const remaining = Math.max(0, total - completed);
            const percent = total ? Math.round((completed / total) * 100) : 0;
            const circumference = 245.04;

            panel.dataset.completed = String(completed);
            panel.querySelector("[data-progress-completed]").textContent = String(completed);
            panel.querySelector("[data-progress-remaining]").textContent = String(remaining);
            panel.querySelector("[data-progress-percent]").textContent = `${percent}%`;
            panel.querySelector("[data-progress-bar-fill]").style.width = `${percent}%`;
            panel.querySelector("[role='progressbar']").setAttribute("aria-valuenow", String(completed));
            panel.querySelector("[role='progressbar']").setAttribute(
                "aria-valuetext",
                `${percent}% completed`
            );
            panel.querySelector("[data-progress-ring-fill]").style.strokeDashoffset =
                String(circumference * (1 - percent / 100));
        });
    }
});
