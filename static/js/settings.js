document.addEventListener("DOMContentLoaded", () => {
    const themeToggle = document.querySelector("[data-theme-toggle]");
    const preference = document.querySelector("[data-motion-preference]");
    const themeColorMeta = document.querySelector('meta[name="theme-color"]');
    const updateTheme = (isDark, persist) => {
        document.documentElement.dataset.theme = isDark ? "dark" : "light";
        if (themeColorMeta) themeColorMeta.content = isDark ? "#0B1B32" : "#102B50";
        if (themeToggle) {
            themeToggle.checked = isDark;
            themeToggle.setAttribute("aria-checked", String(isDark));
        }
        if (persist) {
            try {
                localStorage.setItem("notevault-theme", isDark ? "dark" : "light");
            } catch {
                window.noteVaultToast?.(
                    "Your browser could not save the appearance preference.",
                    "error"
                );
            }
        }
    };

    if (themeToggle) {
        updateTheme(document.documentElement.dataset.theme === "dark", false);
        themeToggle.addEventListener("change", () => {
            updateTheme(themeToggle.checked, true);
        });
        window.addEventListener("storage", (event) => {
            if (event.key === "notevault-theme") {
                updateTheme(event.newValue === "dark", false);
            }
        });
    }

    if (!preference || typeof window.matchMedia !== "function") return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updatePreference = () => {
        preference.textContent = reducedMotion.matches
            ? "Reduced motion enabled"
            : "Standard motion";
    };

    updatePreference();
    if (typeof reducedMotion.addEventListener === "function") {
        reducedMotion.addEventListener("change", updatePreference);
    } else if (typeof reducedMotion.addListener === "function") {
        reducedMotion.addListener(updatePreference);
    }
});
