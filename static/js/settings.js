document.addEventListener("DOMContentLoaded", () => {
    const themeToggle = document.querySelector("[data-theme-toggle]");
    const motionToggle = document.querySelector("[data-motion-toggle]");
    const motionStatus = document.querySelector("[data-motion-status]");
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

    if (!motionToggle) return;

    const systemMotion = typeof window.matchMedia === "function"
        ? window.matchMedia("(prefers-reduced-motion: reduce)")
        : null;
    const systemPreference = () => systemMotion?.matches ? "reduced" : "full";
    let hasSavedPreference = false;
    let savedMessageTimer = 0;

    try {
        const storedPreference = localStorage.getItem("notevault_motion");
        hasSavedPreference = storedPreference === "full" || storedPreference === "reduced";
    } catch {
        window.noteVaultToast?.(
            "Your browser could not read the motion preference.",
            "error"
        );
    }

    const updateMotion = (mode, persist = false) => {
        const preference = mode === "reduced" ? "reduced" : "full";
        document.documentElement.dataset.motion = preference;
        motionToggle.checked = preference === "reduced";
        motionToggle.setAttribute("aria-checked", String(motionToggle.checked));
        if (motionStatus) {
            motionStatus.textContent = preference === "reduced"
                ? "Reduced motion is on"
                : "Full motion is on";
        }

        if (!persist) return;
        try {
            localStorage.setItem("notevault_motion", preference);
            hasSavedPreference = true;
            if (motionStatus) {
                motionStatus.textContent = "Saved";
                window.clearTimeout(savedMessageTimer);
                savedMessageTimer = window.setTimeout(() => {
                    motionStatus.textContent = preference === "reduced"
                        ? "Reduced motion is on"
                        : "Full motion is on";
                }, 1400);
            }
        } catch {
            window.noteVaultToast?.(
                "Your browser could not save the motion preference.",
                "error"
            );
        }
    };

    updateMotion(document.documentElement.dataset.motion || systemPreference());
    motionToggle.addEventListener("change", () => {
        updateMotion(motionToggle.checked ? "reduced" : "full", true);
    });

    const handleSystemMotionChange = () => {
        if (!hasSavedPreference) updateMotion(systemPreference());
    };
    if (systemMotion?.addEventListener) {
        systemMotion.addEventListener("change", handleSystemMotionChange);
    } else if (systemMotion?.addListener) {
        systemMotion.addListener(handleSystemMotionChange);
    }

    window.addEventListener("storage", (event) => {
        if (event.key !== "notevault_motion") return;
        hasSavedPreference = event.newValue === "full" || event.newValue === "reduced";
        updateMotion(hasSavedPreference ? event.newValue : systemPreference());
    });
});
