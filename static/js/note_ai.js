(() => {
    const dialog = document.getElementById("noteAiDialog");
    if (!dialog) return;

    const title = document.getElementById("noteAiTitle");
    const documentTitle = document.getElementById("noteAiDocumentTitle");
    const status = document.getElementById("noteAiStatus");
    const summaryPanel = document.getElementById("noteAiSummaryPanel");
    const summaryText = document.getElementById("noteAiSummaryText");
    const flashcardsPanel = document.getElementById("noteAiFlashcardsPanel");
    const flashcardsContainer = document.getElementById("noteAiFlashcards");
    const askPanel = document.getElementById("noteAiAskPanel");
    const chatHistory = document.getElementById("noteAiChatHistory");
    const chatForm = document.getElementById("noteAiChatForm");
    const questionInput = document.getElementById("noteAiQuestion");
    const sendButton = document.getElementById("noteAiSend");
    const histories = new Map();
    let activeNoteId = null;

    function showPanel(action) {
        dialog.classList.toggle("is-chat-drawer", action === "ask");
        summaryPanel.hidden = action !== "summary";
        flashcardsPanel.hidden = action !== "flashcards";
        askPanel.hidden = action !== "ask";
        title.textContent = action === "summary"
            ? "Document summary"
            : action === "flashcards" ? "Study flashcards" : "Ask AI";
    }

    function addChatMessage(role, content, className = "") {
        const message = document.createElement("p");
        message.className = `note-ai-chat-message ${role} ${className}`.trim();
        message.textContent = content;
        chatHistory.appendChild(message);
        chatHistory.scrollTop = chatHistory.scrollHeight;
    }

    function renderHistory(noteId) {
        chatHistory.replaceChildren();
        for (const message of histories.get(noteId) || []) {
            addChatMessage(message.role, message.content);
        }
    }

    function renderFlashcards(cards) {
        flashcardsContainer.replaceChildren();
        cards.forEach((card, index) => {
            const button = document.createElement("button");
            button.className = "note-ai-flashcard";
            button.type = "button";
            button.setAttribute("aria-pressed", "false");
            const label = document.createElement("span");
            label.className = "note-ai-card-index";
            label.textContent = `Card ${index + 1}`;
            const content = document.createElement("span");
            content.className = "note-ai-card-content";
            content.textContent = card.front;
            button.append(label, content);
            button.addEventListener("click", () => {
                const flipped = button.getAttribute("aria-pressed") !== "true";
                button.setAttribute("aria-pressed", String(flipped));
                content.textContent = flipped ? card.back : card.front;
                button.classList.toggle("is-flipped", flipped);
            });
            flashcardsContainer.appendChild(button);
        });
    }

    async function runAction(noteId, action, trigger) {
        activeNoteId = String(noteId);
        const noteTitle = trigger.dataset.noteTitle || "Selected note";
        documentTitle.textContent = noteTitle;
        showPanel(action);
        status.textContent = "";
        if (action === "ask") {
            renderHistory(activeNoteId);
            questionInput.focus();
            return;
        }

        const endpoint = `/api/notes/${encodeURIComponent(activeNoteId)}/${action}`;
        trigger.disabled = true;
        status.textContent = action === "summary"
            ? "Preparing the summary..."
            : "Preparing the flashcards...";
        try {
            const response = await fetch(endpoint, { method: "POST" });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Could not load this study tool.");
            if (action === "summary") {
                summaryText.textContent = data.summary;
                status.textContent = data.cached ? "Loaded saved summary." : "";
            } else {
                renderFlashcards(data.flashcards);
                status.textContent = data.cached ? "Loaded saved flashcards." : "";
            }
        } catch (error) {
            status.textContent = error.message;
        } finally {
            trigger.disabled = false;
        }
    }

    document.addEventListener("click", (event) => {
        const trigger = event.target.closest("[data-ai-action][data-note-id]");
        if (!trigger) return;
        if (!dialog.open) dialog.showModal();
        runAction(trigger.dataset.noteId, trigger.dataset.aiAction, trigger);
    });

    document.getElementById("closeNoteAiDialog").addEventListener("click", () => {
        dialog.close();
    });

    chatForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const question = questionInput.value.trim();
        if (!question || activeNoteId === null) return;

        const history = histories.get(activeNoteId) || [];
        addChatMessage("user", question);
        status.textContent = "Thinking...";
        sendButton.disabled = true;
        questionInput.disabled = true;
        try {
            const response = await fetch(`/api/notes/${encodeURIComponent(activeNoteId)}/ask`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ question, history })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Could not answer that question.");
            const updatedHistory = [
                ...history,
                { role: "user", content: question },
                { role: "assistant", content: data.answer }
            ];
            histories.set(activeNoteId, updatedHistory);
            addChatMessage("assistant", data.answer);
            questionInput.value = "";
            status.textContent = "";
        } catch (error) {
            addChatMessage("assistant", error.message, "is-error");
            status.textContent = "";
        } finally {
            sendButton.disabled = false;
            questionInput.disabled = false;
            questionInput.focus();
        }
    });
})();
