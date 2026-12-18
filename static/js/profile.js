document.addEventListener("DOMContentLoaded", () => {
    const counters = document.querySelectorAll("[data-profile-counter]");
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    counters.forEach((counter) => {
        const target = Number(counter.dataset.profileCounter);
        if (!Number.isSafeInteger(target) || target < 0) return;
        if (reduceMotion) {
            counter.textContent = String(target);
            return;
        }

        const startedAt = performance.now();
        const duration = 700;
        const tick = (now) => {
            const progress = Math.min((now - startedAt) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            counter.textContent = String(Math.round(target * eased));
            if (progress < 1) window.requestAnimationFrame(tick);
        };
        window.requestAnimationFrame(tick);
    });
});
