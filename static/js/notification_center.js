(() => {
    const center = document.querySelector("[data-notification-center]");
    if (!center) return;

    const toggle = center.querySelector("[data-notification-toggle]");
    const dropdown = center.querySelector("[data-notification-dropdown]");
    const list = center.querySelector("[data-notification-list]");
    const countBadge = center.querySelector("[data-notification-count]");
    const unreadLabel = center.querySelector("[data-notification-unread]");
    if (!toggle || !dropdown || !list || !countBadge || !unreadLabel) return;

    const showEmpty = (message) => {
        const empty = document.createElement("p");
        empty.className = "notification-empty";
        empty.textContent = message;
        list.replaceChildren(empty);
    };

    const safeLink = (value) => {
        try {
            const url = new URL(value, window.location.origin);
            return url.origin === window.location.origin && url.pathname.startsWith("/")
                ? `${url.pathname}${url.search}${url.hash}`
                : "";
        } catch {
            return "";
        }
    };

    const setUnreadCount = (count) => {
        const unread = Math.max(0, Number(count) || 0);
        countBadge.textContent = unread > 99 ? "99+" : String(unread);
        countBadge.hidden = unread === 0;
        toggle.setAttribute(
            "aria-label",
            unread ? `Notifications, ${unread} unread` : "Notifications"
        );
        unreadLabel.textContent = unread ? `${unread} unread` : "All caught up";
    };

    const renderNotifications = (notifications) => {
        list.replaceChildren();
        if (!notifications.length) {
            showEmpty("You're all caught up.");
            return;
        }
        for (const notification of notifications) {
            const linkUrl = safeLink(notification.link_url);
            if (!linkUrl) continue;
            const link = document.createElement("a");
            link.className = "notification-item";
            if (!notification.is_read) link.classList.add("is-unread");
            link.href = linkUrl;
            link.dataset.notificationId = String(notification.id);

            const title = document.createElement("strong");
            title.textContent = notification.title || "NoteVault notification";
            const message = document.createElement("span");
            message.textContent = notification.message || "";
            const date = document.createElement("time");
            date.textContent = notification.created_at
                ? new Date(notification.created_at).toLocaleString()
                : "";
            link.append(title, message, date);
            list.append(link);
        }
        if (!list.childElementCount) showEmpty("No notifications to display.");
    };

    const loadNotifications = async () => {
        try {
            const response = await fetch("/api/notifications", {
                headers: { Accept: "application/json" },
                credentials: "same-origin"
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Could not load notifications.");
            setUnreadCount(data.unread_count);
            renderNotifications(Array.isArray(data.notifications) ? data.notifications : []);
        } catch {
            setUnreadCount(0);
            showEmpty("Notifications are temporarily unavailable.");
        }
    };

    toggle.addEventListener("click", async () => {
        const isOpen = !dropdown.hidden;
        dropdown.hidden = isOpen;
        toggle.setAttribute("aria-expanded", String(!isOpen));
        if (!isOpen) await loadNotifications();
    });

    list.addEventListener("click", async (event) => {
        const link = event.target.closest("[data-notification-id]");
        if (!link) return;
        event.preventDefault();
        try {
            const response = await fetch(
                `/api/notifications/${encodeURIComponent(link.dataset.notificationId)}/read`,
                {
                    method: "POST",
                    headers: { Accept: "application/json" },
                    credentials: "same-origin"
                }
            );
            if (!response.ok) {
                throw new Error("This notification could not be marked as read.");
            }
        } catch (error) {
            window.noteVaultToast?.(
                error.message || "This notification could not be marked as read.",
                "error"
            );
        } finally {
            window.location.assign(link.href);
        }
    });

    document.addEventListener("click", (event) => {
        if (!center.contains(event.target) && !dropdown.hidden) {
            dropdown.hidden = true;
            toggle.setAttribute("aria-expanded", "false");
        }
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !dropdown.hidden) {
            dropdown.hidden = true;
            toggle.setAttribute("aria-expanded", "false");
            toggle.focus();
        }
    });

    loadNotifications();
})();
