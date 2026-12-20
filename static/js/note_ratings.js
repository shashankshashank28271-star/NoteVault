(() => {
    document.querySelectorAll("[data-review-form]").forEach((form) => {
        const value = form.querySelector("[data-review-value]");
        const submit = form.querySelector(".note-review-submit");
        const stars = [...form.querySelectorAll("[data-review-star]")];
        if (!value || !submit || !stars.length) return;

        const renderStars = (score, preview = false) => {
            for (const star of stars) {
                const active = Number(star.dataset.reviewStar) <= score;
                star.classList.toggle("is-selected", active && !preview);
                star.classList.toggle("is-preview", active && preview);
                star.textContent = active ? "★" : "☆";
                star.setAttribute(
                    "aria-pressed",
                    String(!preview && Number(star.dataset.reviewStar) === score)
                );
            }
        };

        stars.forEach((star) => {
            star.addEventListener("click", () => {
                value.value = star.dataset.reviewStar;
                submit.disabled = false;
                renderStars(Number(value.value));
            });
            star.addEventListener("pointerenter", (event) => {
                if (event.pointerType !== "touch") {
                    renderStars(Number(star.dataset.reviewStar), true);
                }
            });
        });

        const picker = form.querySelector(".note-review-star-picker");
        picker?.addEventListener("pointerleave", () => {
            renderStars(Number(value.value) || 0);
        });
        renderStars(0);
    });
})();
