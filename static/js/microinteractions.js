(() => {
    const holdButtons = new WeakMap();
    const activeHoldButtons = new Set();
    const authorizedHoldClicks = new WeakSet();
    const reduceMotion = typeof window.matchMedia === "function"
        && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const holdProgressProperty = "--micro-hold-progress";
    let pendingConfirmation = null;

    const getToastRegion = () => {
        let region = document.querySelector("[data-toast-region]");
        if (region) return region;
        region = document.createElement("div");
        region.className = "flash-container toast-region";
        region.dataset.toastRegion = "";
        region.setAttribute("aria-label", "Notifications");
        const main = document.querySelector("main");
        document.body.insertBefore(region, main || document.body.firstChild);
        return region;
    };

    const dismissToast = (toast) => {
        if (!toast || !toast.isConnected) return;
        toast.classList.add("is-dismissing");
        window.setTimeout(() => toast.remove(), reduceMotion ? 0 : 180);
    };

    const initializeToastMessages = () => {
        const region = getToastRegion();
        region.querySelectorAll(".alert").forEach((toast) => {
            if (toast.dataset.toastReady) return;
            toast.dataset.toastReady = "true";
            if (toast.classList.contains("success")) {
                window.setTimeout(() => dismissToast(toast), 6500);
            }
        });

        document.addEventListener("click", (event) => {
            const dismissButton = event.target.closest("[data-toast-dismiss]");
            if (dismissButton) dismissToast(dismissButton.closest(".alert"));
        });
    };

    const showToast = (message, type = "info") => {
        const text = String(message || "").trim();
        if (!text) return null;
        const region = getToastRegion();
        const toast = document.createElement("div");
        const kind = ["success", "error", "warning"].includes(type) ? type : "info";
        toast.className = `alert ${kind}`;
        toast.setAttribute("role", kind === "error" ? "alert" : "status");

        const copy = document.createElement("span");
        copy.className = "alert-message";
        copy.textContent = text;
        const dismissButton = document.createElement("button");
        dismissButton.className = "alert-dismiss";
        dismissButton.type = "button";
        dismissButton.dataset.toastDismiss = "";
        dismissButton.setAttribute("aria-label", "Dismiss notification");
        dismissButton.textContent = "×";
        toast.append(copy, dismissButton);
        region.append(toast);
        if (kind === "success") {
            window.setTimeout(() => dismissToast(toast), 6500);
        }
        return toast;
    };

    window.noteVaultToast = showToast;

    const initializeMobileMenu = () => {
        const toggle = document.getElementById("mobileMenuToggle");
        const drawer = document.getElementById("mobileMenuDrawer");
        const backdrop = document.querySelector("[data-mobile-menu-close].mobile-menu-backdrop");
        if (!toggle || !drawer || !backdrop) return;

        let closeTimer = 0;
        const close = (restoreFocus = true) => {
            if (drawer.hidden) return;
            drawer.classList.remove("is-open");
            backdrop.classList.remove("is-open");
            toggle.setAttribute("aria-expanded", "false");
            toggle.setAttribute("aria-label", "Open navigation menu");
            drawer.setAttribute("aria-hidden", "true");
            drawer.inert = true;
            document.body.classList.remove("mobile-menu-open");
            window.clearTimeout(closeTimer);
            closeTimer = window.setTimeout(() => {
                drawer.hidden = true;
                backdrop.hidden = true;
            }, reduceMotion ? 0 : 240);
            if (restoreFocus) toggle.focus();
        };

        const open = () => {
            window.clearTimeout(closeTimer);
            drawer.hidden = false;
            backdrop.hidden = false;
            drawer.inert = false;
            drawer.setAttribute("aria-hidden", "false");
            toggle.setAttribute("aria-expanded", "true");
            toggle.setAttribute("aria-label", "Close navigation menu");
            document.body.classList.add("mobile-menu-open");
            window.requestAnimationFrame(() => {
                drawer.classList.add("is-open");
                backdrop.classList.add("is-open");
                drawer.querySelector("a")?.focus();
            });
        };

        toggle.addEventListener("click", () => {
            if (drawer.hidden) open();
            else close();
        });
        backdrop.addEventListener("click", () => close());
        drawer.querySelectorAll("[data-mobile-menu-close]").forEach((button) => {
            button.addEventListener("click", () => close());
        });
        drawer.querySelectorAll("a").forEach((link) => {
            link.addEventListener("click", () => close(false));
        });
        drawer.addEventListener("keydown", (event) => {
            if (event.key === "Escape") {
                event.preventDefault();
                close();
                return;
            }
            if (event.key !== "Tab") return;
            const focusable = [...drawer.querySelectorAll("a[href], button:not([disabled])")];
            if (!focusable.length) return;
            const first = focusable[0];
            const last = focusable[focusable.length - 1];
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first.focus();
            }
        });
    };

    const initializeBackToTop = () => {
        const button = document.getElementById("backToTop");
        if (!button) return;
        const updateVisibility = () => {
            button.hidden = window.scrollY < 300;
        };
        window.addEventListener("scroll", updateVisibility, { passive: true });
        updateVisibility();
        button.addEventListener("click", () => {
            window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
        });
    };

    const initializeStickyHeader = () => {
        const navbar = document.querySelector(".navbar");
        if (!navbar) return;
        const updateState = () => navbar.classList.toggle("is-scrolled", window.scrollY > 8);
        window.addEventListener("scroll", updateState, { passive: true });
        updateState();
    };

    const readCopyValue = (button) => {
        if (button.dataset.copyText !== undefined) return button.dataset.copyText;
        if (button.dataset.copyPageUrl !== undefined) return window.location.href;
        const panel = button.dataset.copyPanel
            ? document.querySelector(button.dataset.copyPanel)
            : null;
        return panel ? panel.innerText.trim() : "";
    };

    const fallbackCopy = (text) => {
        const input = document.createElement("textarea");
        input.value = text;
        input.setAttribute("readonly", "");
        input.style.position = "fixed";
        input.style.opacity = "0";
        document.body.append(input);
        input.select();
        const copied = document.execCommand("copy");
        input.remove();
        if (!copied) throw new Error("Copy is not available in this browser.");
    };

    const initializeCopyButtons = () => {
        document.addEventListener("click", async (event) => {
            const button = event.target.closest("[data-copy-text], [data-copy-panel], [data-copy-page-url]");
            if (!button || button.disabled) return;
            const text = readCopyValue(button);
            if (!text) {
                showToast("There is nothing to copy yet.", "error");
                return;
            }

            if (!button.dataset.copyOriginalLabel) {
                button.dataset.copyOriginalLabel = button.textContent.trim() || "Copy";
            }
            button.disabled = true;
            try {
                if (navigator.clipboard && window.isSecureContext) {
                    try {
                        await navigator.clipboard.writeText(text);
                    } catch {
                        fallbackCopy(text);
                    }
                } else {
                    fallbackCopy(text);
                }
                button.textContent = "Copied ✓";
                showToast("Copied to clipboard.", "success");
                window.setTimeout(() => {
                    if (!button.isConnected) return;
                    button.textContent = button.dataset.copyOriginalLabel;
                    button.disabled = false;
                }, 2000);
            } catch (error) {
                button.disabled = false;
                showToast(error.message || "Could not copy this text.", "error");
            }
        });
    };

    const initializeConfirmations = () => {
        const dialog = document.getElementById("confirmActionDialog");
        if (!dialog) return;
        const heading = document.getElementById("confirmActionTitle");
        const message = document.getElementById("confirmActionMessage");
        const accept = dialog.querySelector("[data-confirm-accept]");
        const cancel = dialog.querySelector("[data-confirm-cancel]");
        if (!heading || !message || !accept || !cancel) return;

        document.addEventListener("click", (event) => {
            const button = event.target.closest("[data-confirm-message]");
            if (!button || button.dataset.confirmApproved === "true") return;
            event.preventDefault();
            event.stopImmediatePropagation();
            pendingConfirmation = button;
            heading.textContent = button.dataset.confirmTitle || "Confirm this action";
            message.textContent = button.dataset.confirmMessage;
            accept.textContent = button.dataset.confirmLabel || "Continue";
            dialog.showModal();
            cancel.focus();
        }, true);

        const close = () => {
            dialog.close();
            pendingConfirmation?.focus();
            pendingConfirmation = null;
        };
        cancel.addEventListener("click", close);
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog) close();
        });
        accept.addEventListener("click", () => {
            const button = pendingConfirmation;
            if (!button) {
                close();
                return;
            }
            close();
            const form = button.form;
            if (!form) return;
            button.dataset.confirmApproved = "true";
            if (typeof form.requestSubmit === "function") form.requestSubmit(button);
            else form.submit();
        });
        dialog.addEventListener("cancel", () => {
            pendingConfirmation?.focus();
            pendingConfirmation = null;
        });
    };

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
            if (button.dataset.confirmApproved === "true") {
                delete button.dataset.confirmApproved;
                authorizedHoldClicks.add(button);
                window.setTimeout(() => authorizedHoldClicks.delete(button), 0);
                return;
            }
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
        initializeToastMessages();
        initializeMobileMenu();
        initializeBackToTop();
        initializeStickyHeader();
        initializeCopyButtons();
        initializeProgressButtons();
        initializeGlideTracks();
        initializeHandoff();
        initializeHoldButtons();
        initializeConfirmations();
        initializeSubmitProgress();
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize, { once: true });
    } else {
        initialize();
    }
})();
