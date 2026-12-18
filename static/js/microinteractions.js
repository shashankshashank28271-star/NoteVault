(() => {
    const holdButtons = new WeakMap();
    const activeHoldButtons = new Set();
    const authorizedHoldClicks = new WeakSet();
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const holdProgressProperty = "--micro-hold-progress";

    const getHoldDuration = (button) => {
        const value = getComputedStyle(button).getPropertyValue("--micro-hold-duration").trim();
        const amount = Number.parseFloat(value);
        if (!Number.isFinite(amount) || amount <= 0) return 1200;
        return value.endsWith("s") && !value.endsWith("ms") ? amount * 1000 : amount;
    };

    const resetHold = (button) => {
        const state = holdButtons.get(button);
        if (state && state.frame) window.cancelAnimationFrame(state.frame);
        holdButtons.delete(button);
        activeHoldButtons.delete(button);
        button.classList.remove("is-holding", "is-hold-ready");
        button.style.setProperty(holdProgressProperty, "0%");
        delete button.dataset.microHoldConfirmed;
    };

    const confirmHold = (button, state) => {
        if (button.disabled || holdButtons.get(button) !== state) {
            resetHold(button);
            return;
        }

        if (state.frame) window.cancelAnimationFrame(state.frame);
        state.frame = 0;
        button.style.setProperty(holdProgressProperty, "100%");
        button.classList.remove("is-holding");
        button.classList.add("is-hold-ready");
        button.dataset.microHoldConfirmed = "true";
        button.click();
    };

    const startHold = (button, inputType, pointerId) => {
        if (button.disabled) return;
        resetHold(button);

        const state = {
            startedAt: performance.now(),
            duration: getHoldDuration(button),
            frame: 0,
            inputType,
            pointerId,
        };
        holdButtons.set(button, state);
        activeHoldButtons.add(button);
        button.classList.add("is-holding");
        button.style.setProperty(holdProgressProperty, "0%");
        if (!button.hasAttribute("aria-description")) {
            button.setAttribute("aria-description", "Press and hold to confirm.");
        }

        if (reduceMotion) return;

        const updateProgress = (now) => {
            if (holdButtons.get(button) !== state) return;
            const progress = Math.min((now - state.startedAt) / state.duration, 1);
            button.style.setProperty(holdProgressProperty, `${progress * 100}%`);
            if (progress >= 1) {
                confirmHold(button, state);
                return;
            }
            state.frame = window.requestAnimationFrame(updateProgress);
        };
        state.frame = window.requestAnimationFrame(updateProgress);
    };

    const finishOrCancelHold = (button) => {
        const state = holdButtons.get(button);
        if (!state) return;
        if (performance.now() - state.startedAt >= state.duration) {
            confirmHold(button, state);
        } else {
            resetHold(button);
        }
    };

    const initializeProgressButtons = () => {
        document.querySelectorAll("form").forEach((form) => {
            const path = new URL(form.action, window.location.href).pathname.replace(/\/+$/, "");
            const supportedForm = form.id === "uploadForm"
                || form.hasAttribute("data-signup-form")
                || form.querySelector("[data-profile-submit]")
                || ["/login", "/signup", "/register", "/profile"].includes(path);
            if (!supportedForm) return;

            const button = form.querySelector('button[type="submit"], input[type="submit"]');
            if (!button) return;
            button.dataset.microProgress = "";
            if (button instanceof HTMLInputElement) {
                button.dataset.microOriginalLabel = button.value;
            } else {
                button.dataset.microOriginalLabel = button.textContent.trim();
            }
        });
    };

    const initializeGlideTracks = () => {
        const selectors = [
            "[data-micro-glide]",
            ".desktop-nav-links",
            ".mobile-bottom-nav",
            ".community-feed-tabs",
            ".community-branch-tabs",
            ".branch-filter-pills",
            ".semester-filter-pills",
            "[data-branch-pills]",
            "[data-semester-pills]",
        ];
        const tracks = new Set(document.querySelectorAll(selectors.join(",")));

        tracks.forEach((track) => {
            const items = Array.from(track.querySelectorAll(
                ":scope > a, :scope > button, :scope > [role='tab'], :scope > [data-micro-glide-item]"
            ));
            if (!items.length) return;

            track.classList.add("micro-glide-track");
            let indicator = track.querySelector(":scope > .micro-glide-indicator");
            if (!indicator) {
                indicator = document.createElement("span");
                indicator.className = "micro-glide-indicator";
                indicator.setAttribute("aria-hidden", "true");
                track.prepend(indicator);
            }
            items.forEach((item) => item.classList.add("micro-glide-item"));

            const activeItem = () => items.find((item) => (
                item.classList.contains("is-active")
                || item.getAttribute("aria-current") === "page"
                || item.getAttribute("aria-selected") === "true"
                || item.getAttribute("aria-pressed") === "true"
            )) || items.find((item) => {
                if (!item.matches("a[href]")) return false;
                const url = new URL(item.href, window.location.href);
                return url.origin === window.location.origin
                    && url.pathname.replace(/\/+$/, "") === window.location.pathname.replace(/\/+$/, "");
            });

            const moveIndicator = (item) => {
                if (!item || !item.isConnected) return;
                const trackRect = track.getBoundingClientRect();
                const itemRect = item.getBoundingClientRect();
                indicator.style.setProperty("--micro-glide-x", `${itemRect.left - trackRect.left}px`);
                indicator.style.setProperty("--micro-glide-y", `${itemRect.top - trackRect.top}px`);
                indicator.style.setProperty("--micro-glide-width", `${itemRect.width}px`);
                indicator.style.setProperty("--micro-glide-height", `${itemRect.height}px`);
                track.classList.add("is-micro-glide-ready");
            };

            const initial = activeItem();
            if (initial) moveIndicator(initial);

            track.addEventListener("pointerover", (event) => {
                const item = event.target.closest(".micro-glide-item");
                if (item && track.contains(item)) moveIndicator(item);
            });
            track.addEventListener("focusin", (event) => {
                const item = event.target.closest(".micro-glide-item");
                if (item && track.contains(item)) moveIndicator(item);
            });
            track.addEventListener("pointerleave", () => moveIndicator(activeItem()));
            track.addEventListener("click", (event) => {
                const item = event.target.closest(".micro-glide-item");
                if (item && track.contains(item)) moveIndicator(item);
            });

            if ("ResizeObserver" in window) {
                new ResizeObserver(() => moveIndicator(activeItem())).observe(track);
            } else {
                window.addEventListener("resize", () => moveIndicator(activeItem()), { passive: true });
            }
        });
    };

    const initializeHandoff = () => {
        if (reduceMotion) return;
        const loadedItems = document.querySelectorAll(
            ".note-item-card:not(.notes-skeleton-card), .note-feed-card, .dashboard-stat-card"
        );
        loadedItems.forEach((item) => item.setAttribute("data-micro-handoff", ""));
        window.requestAnimationFrame(() => {
            loadedItems.forEach((item) => item.classList.add("is-micro-ready"));
        });
    };

    const initializeHoldButtons = () => {
        document.querySelectorAll(".btn-hold-confirm").forEach((button) => {
            if (!button.hasAttribute("aria-description")) {
                button.setAttribute("aria-description", "Press and hold to confirm.");
            }
            button.addEventListener("pointerleave", () => {
                const state = holdButtons.get(button);
                if (state && state.inputType === "pointer") resetHold(button);
            });
        });

        document.addEventListener("pointerdown", (event) => {
            if (event.button !== 0 || event.isPrimary === false) return;
            const button = event.target.closest(".btn-hold-confirm");
            if (!button) return;
            startHold(button, "pointer", event.pointerId);
        });

        document.addEventListener("pointerup", (event) => {
            document.querySelectorAll(".btn-hold-confirm.is-holding").forEach((button) => {
                const state = holdButtons.get(button);
                if (state && state.inputType === "pointer" && state.pointerId === event.pointerId) {
                    finishOrCancelHold(button);
                }
            });
        });

        document.addEventListener("pointercancel", (event) => {
            document.querySelectorAll(".btn-hold-confirm.is-holding").forEach((button) => {
                const state = holdButtons.get(button);
                if (state && state.inputType === "pointer" && state.pointerId === event.pointerId) {
                    resetHold(button);
                }
            });
        });

        document.addEventListener("keydown", (event) => {
            if (event.repeat || (event.key !== " " && event.key !== "Enter")) return;
            const button = event.target.closest(".btn-hold-confirm");
            if (!button) return;
            event.preventDefault();
            startHold(button, "keyboard");
        });

        document.addEventListener("keyup", (event) => {
            if (event.key !== " " && event.key !== "Enter") return;
            const button = event.target.closest(".btn-hold-confirm");
            if (button) finishOrCancelHold(button);
        });

        window.addEventListener("blur", () => {
            Array.from(activeHoldButtons).forEach(resetHold);
        });

        document.addEventListener("click", (event) => {
            const button = event.target.closest(".btn-hold-confirm");
            if (!button) return;
            if (button.dataset.microHoldConfirmed === "true") {
                delete button.dataset.microHoldConfirmed;
                authorizedHoldClicks.add(button);
                window.setTimeout(() => authorizedHoldClicks.delete(button), 0);
                resetHold(button);
                return;
            }

            event.preventDefault();
            event.stopImmediatePropagation();
            resetHold(button);
        }, true);

        document.addEventListener("submit", (event) => {
            const button = event.submitter;
            if (!button || !button.classList.contains("btn-hold-confirm")) return;
            if (authorizedHoldClicks.has(button)) {
                authorizedHoldClicks.delete(button);
                return;
            }
            event.preventDefault();
        }, true);
    };

    const initializeSubmitProgress = () => {
        const progressButtons = Array.from(document.querySelectorAll("[data-micro-progress]"));
        progressButtons.forEach((button) => {
            new MutationObserver(() => {
                if (button.getAttribute("aria-busy") !== "true" && !button.disabled) {
                    button.classList.remove("is-micro-loading");
                }
            }).observe(button, { attributes: true, attributeFilter: ["aria-busy", "disabled"] });
        });

        document.addEventListener("submit", (event) => {
            const form = event.target;
            const button = event.submitter || form.querySelector("[data-micro-progress]");
            if (!button || !button.hasAttribute("data-micro-progress")) return;
            if (event.defaultPrevented && (form.id !== "uploadForm" || button.getAttribute("aria-busy") !== "true")) {
                return;
            }
            button.classList.add("is-micro-loading");
            if (form.id !== "uploadForm") {
                button.disabled = true;
                button.setAttribute("aria-busy", "true");
            }
        });

        window.addEventListener("pageshow", () => {
            progressButtons.forEach((button) => {
                const form = button.closest("form");
                if (!form || form.id === "uploadForm" || button.getAttribute("aria-busy") !== "true") return;
                button.disabled = false;
                button.removeAttribute("aria-busy");
                button.classList.remove("is-micro-loading");
                if (button instanceof HTMLInputElement) {
                    button.value = button.dataset.microOriginalLabel || button.value;
                } else if (!button.matches("[data-profile-submit]")) {
                    button.textContent = button.dataset.microOriginalLabel || button.textContent;
                }
            });
        });
    };

    const initialize = () => {
        initializeProgressButtons();
        initializeGlideTracks();
        initializeHandoff();
        initializeHoldButtons();
        initializeSubmitProgress();
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize, { once: true });
    } else {
        initialize();
    }
})();
