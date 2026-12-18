(() => {
    const home = document.querySelector(".home-page");
    const prefersReducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;
    if (!home || prefersReducedMotion || !("IntersectionObserver" in window)) return;

    const revealItems = home.querySelectorAll("[data-home-reveal]");
    if (!revealItems.length) return;

    home.classList.add("home-reveal-ready");
    const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            entry.target.classList.add("is-revealed");
            observer.unobserve(entry.target);
        });
    }, {
        threshold: 0.12,
        rootMargin: "0px 0px -24px 0px",
    });

    revealItems.forEach((item) => observer.observe(item));
})();
