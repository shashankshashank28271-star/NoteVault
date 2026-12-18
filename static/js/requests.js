document.addEventListener("DOMContentLoaded", () => {
    const search = document.querySelector("[data-request-search]");
    const statusFilter = document.querySelector("[data-request-status-filter]");
    const cards = Array.from(document.querySelectorAll("[data-request-card]"));
    const sections = Array.from(document.querySelectorAll("[data-request-section]"));
    const resultsCount = document.querySelector("[data-request-results-count]");
    const noResults = document.querySelector("[data-request-no-results]");
    const openCount = document.querySelector("[data-open-request-count]");

    if (!search || !statusFilter || !cards.length) return;

    const filterRequests = () => {
        const query = search.value.trim().toLocaleLowerCase();
        const status = statusFilter.value;
        let visibleCount = 0;
        let visibleOpenCount = 0;

        cards.forEach((card) => {
            const matchesText = card.textContent.toLocaleLowerCase().includes(query);
            const matchesStatus = status === "all" || card.dataset.requestStatus === status;
            const visible = matchesText && matchesStatus;
            card.hidden = !visible;
            if (!visible) return;

            visibleCount += 1;
            if (card.dataset.requestStatus === "open") visibleOpenCount += 1;
        });

        sections.forEach((section) => {
            const sectionCards = Array.from(section.querySelectorAll("[data-request-card]"));
            if (sectionCards.length) {
                section.hidden = sectionCards.every((card) => card.hidden);
            } else {
                section.hidden = Boolean(query) ||
                    (status !== "all" && section.dataset.requestSection !== status);
            }
        });

        resultsCount.textContent =
            `${visibleCount} ${visibleCount === 1 ? "request" : "requests"}`;
        openCount.textContent = String(visibleOpenCount);
        noResults.hidden = visibleCount > 0;
    };

    search.addEventListener("input", filterRequests);
    statusFilter.addEventListener("change", filterRequests);
    filterRequests();
});
