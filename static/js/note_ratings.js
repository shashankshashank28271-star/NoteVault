(() => {
    const formatSummary = (average, count) => `${Number(average).toFixed(1)} ★ (${count})`;

    const updateWidgets = (noteId, average, count, userRating) => {
        document.querySelectorAll("[data-note-rating]").forEach((widget) => {
            if (widget.dataset.noteId !== noteId) return;
            widget.dataset.average = String(average);
            widget.dataset.count = String(count);
            widget.dataset.userRating = String(userRating);

            const summary = widget.querySelector("[data-rating-summary]");
            if (summary) summary.textContent = formatSummary(average, count);
            widget.querySelectorAll("[data-rating-value]").forEach((button) => {
                const score = Number(button.dataset.ratingValue);
                button.classList.toggle("is-selected", score <= userRating);
                button.setAttribute("aria-pressed", String(score === userRating));
            });
        });
    };

    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-rating-value]");
        if (!button || button.disabled) return;

        const widget = button.closest("[data-note-rating]");
        if (!widget) return;

        const noteId = widget.dataset.noteId;
        const rating = Number(button.dataset.ratingValue);
        const priorAverage = Number(widget.dataset.average) || 0;
        const priorCount = Number(widget.dataset.count) || 0;
        const priorUserRating = Number(widget.dataset.userRating) || 0;
        const nextCount = priorCount + (priorUserRating ? 0 : 1);
        const nextAverage = nextCount
            ? Math.round(((priorAverage * priorCount - priorUserRating + rating) / nextCount) * 10) / 10
            : rating;
        const status = widget.querySelector("[data-rating-status]");
        const group = widget.querySelector(".note-rating-stars");

        if (group) group.querySelectorAll("button").forEach((star) => { star.disabled = true; });
        if (status) status.textContent = "Saving rating...";
        updateWidgets(noteId, nextAverage, nextCount, rating);

        try {
            const response = await fetch(widget.dataset.rateUrl, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ rating })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Could not save your rating.");

            updateWidgets(
                noteId,
                Number(data.average_rating) || 0,
                Number(data.rating_count) || 0,
                Number(data.user_rating) || rating
            );
            if (status) status.textContent = "Rating saved.";
            window.noteVaultToast?.("Rating saved.", "success");
        } catch (error) {
            updateWidgets(noteId, priorAverage, priorCount, priorUserRating);
            if (status) status.textContent = error.message || "Could not save your rating.";
            window.noteVaultToast?.(error.message || "Could not save your rating.", "error");
        } finally {
            if (group) group.querySelectorAll("button").forEach((star) => { star.disabled = false; });
        }
    });

    document.addEventListener("pointerover", (event) => {
        const button = event.target.closest("[data-rating-value]");
        if (!button || event.pointerType === "touch") return;
        const group = button.closest(".note-rating-stars");
        if (!group) return;
        const hoveredScore = Number(button.dataset.ratingValue);
        group.querySelectorAll("[data-rating-value]").forEach((star) => {
            star.classList.toggle("is-preview", Number(star.dataset.ratingValue) <= hoveredScore);
        });
    });

    document.addEventListener("pointerout", (event) => {
        const group = event.target.closest(".note-rating-stars");
        if (!group || group.contains(event.relatedTarget)) return;
        group.querySelectorAll(".is-preview").forEach((star) => star.classList.remove("is-preview"));
    });
})();
