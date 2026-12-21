// Persistent desktop sidebar collapse control for the shared workspace layout.
(() => {
    const root = document.documentElement;
    const toggles = [...document.querySelectorAll("[data-sidebar-toggle]")];
    if (!toggles.length) return;

    const desktop = window.matchMedia("(min-width: 769px)");
    let collapsed = root.dataset.sidebarCollapsed === "true";

    const syncControls = () => {
        const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
        toggles.forEach((toggle) => {
            toggle.setAttribute("aria-label", label);
            toggle.setAttribute("title", label);
            toggle.setAttribute("aria-expanded", String(!collapsed));
        });
    };

    const setCollapsed = (next, persist = true) => {
        collapsed = Boolean(next);
        root.dataset.sidebarCollapsed = String(collapsed);
        syncControls();
        if (persist) {
            try {
                localStorage.setItem("notevault_sidebar_collapsed", String(collapsed));
            } catch {
                // The in-page toggle still works when storage is unavailable.
            }
        }
    };

    syncControls();
    toggles.forEach((toggle) => {
        toggle.addEventListener("click", () => {
            if (desktop.matches) setCollapsed(!collapsed);
        });
    });

    document.addEventListener("keydown", (event) => {
        if (
            !desktop.matches
            || !(event.ctrlKey || event.metaKey)
            || event.altKey
            || event.shiftKey
            || event.key.toLowerCase() !== "b"
        ) return;

        const target = event.target;
        if (
            target instanceof HTMLElement
            && (target.isContentEditable || target.closest("input, textarea, select"))
        ) return;

        event.preventDefault();
        setCollapsed(!collapsed);
    });
})();
