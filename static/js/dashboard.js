(() => {
    const root = document.querySelector(".dashboard-premium");
    if (!root) return;

    const revealItems = Array.from(root.querySelectorAll("[data-dashboard-reveal]"));
    const counters = Array.from(root.querySelectorAll("[data-dashboard-counter]"));
    const progressBars = Array.from(root.querySelectorAll("[data-dashboard-progress-bar]"));
    const progressRings = Array.from(root.querySelectorAll(".dashboard-progress-ring-value"));
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (reduceMotion || !("IntersectionObserver" in window)) {
        return;
    }

    document.documentElement.classList.add("dashboard-motion-ready");

    revealItems.forEach((element, index) => {
        element.style.setProperty("--dashboard-reveal-delay", `${Math.min(index * 55, 275)}ms`);
    });
    progressBars.forEach((bar) => {
        bar.style.width = "0%";
    });
    progressRings.forEach((ring) => {
        ring.style.strokeDashoffset = "314.16";
    });
    counters.forEach((counter) => {
        counter.textContent = "0";
    });

    const animateCounter = (element) => {
        const target = Number(element.dataset.dashboardCounter);
        if (!Number.isSafeInteger(target) || target < 0) return;
        if (target === 0) {
            element.textContent = "0";
            return;
        }

        const startedAt = performance.now();
        const duration = 850;
        const tick = (now) => {
            const progress = Math.min((now - startedAt) / duration, 1);
            const eased = 1 - Math.pow(1 - progress, 3);
            element.textContent = String(Math.round(target * eased));
            if (progress < 1) requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
    };

    const revealObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const element = entry.target;
            element.classList.add("is-visible");
            observer.unobserve(element);

            const counter = element.querySelector("[data-dashboard-counter]");
            if (counter) animateCounter(counter);

            const bar = element.querySelector("[data-dashboard-progress-bar]");
            if (bar) {
                const progress = Number(bar.dataset.dashboardProgressBar);
                if (Number.isFinite(progress)) {
                    requestAnimationFrame(() => {
                        bar.style.width = `${Math.max(0, Math.min(progress, 100))}%`;
                    });
                }
            }

            const ring = element.querySelector(".dashboard-progress-ring-value");
            if (ring) {
                const ringContainer = element.querySelector(".dashboard-progress-ring");
                const progress = ringContainer ? Number(ringContainer.dataset.dashboardRing) : NaN;
                if (Number.isFinite(progress)) {
                    requestAnimationFrame(() => {
                        ring.style.strokeDashoffset = String(314.16 * (1 - Math.max(0, Math.min(progress, 100)) / 100));
                    });
                }
            }
        });
    }, { threshold: 0.12 });

    revealItems.forEach((element) => revealObserver.observe(element));
})();
