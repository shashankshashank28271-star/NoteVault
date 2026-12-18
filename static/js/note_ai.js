// Browser interactions for NoteVault note study tools.
// Changes here can affect summaries, flashcards, and document Q&A.

// CONTROLS: Handles this browser interaction for note study tools.
(() => {
    // CONTROLS: Keeps track of the dialog.
    const dialog = document.getElementById("noteAiDialog");
    if (!dialog) return;

    // CONTROLS: Keeps track of the title.
    const title = document.getElementById("noteAiTitle");
    // CONTROLS: Keeps track of the document title.
    const documentTitle = document.getElementById("noteAiDocumentTitle");
    // CONTROLS: Keeps track of the status.
    const status = document.getElementById("noteAiStatus");
    // CONTROLS: Keeps track of the summary panel.
    const summaryPanel = document.getElementById("noteAiSummaryPanel");
    // CONTROLS: Keeps track of the summary text.
    const summaryText = document.getElementById("noteAiSummaryText");
    // CONTROLS: Keeps track of the flashcards panel.
    const flashcardsPanel = document.getElementById("noteAiFlashcardsPanel");
    // CONTROLS: Keeps track of the flashcards container.
    const flashcardsContainer = document.getElementById("noteAiFlashcards");
    // CONTROLS: Keeps track of the ask panel.
    const askPanel = document.getElementById("noteAiAskPanel");
    // CONTROLS: Keeps track of the chat history.
    const chatHistory = document.getElementById("noteAiChatHistory");
    // CONTROLS: Keeps track of the chat form.
    const chatForm = document.getElementById("noteAiChatForm");
    // CONTROLS: Keeps track of the question input.
    const questionInput = document.getElementById("noteAiQuestion");
    // CONTROLS: Keeps track of the send button.
    const sendButton = document.getElementById("noteAiSend");
    // CONTROLS: Keeps track of the histories.
    const histories = new Map();
    // CONTROLS: Keeps track of the active note id.
    let activeNoteId = null;

    async function readResponse(response) {
        try {
            const data = await response.json();
            return data && typeof data === "object" ? data : {};
        } catch {
            return {};
        }
    }

    function responseError(data, fallback) {
        return typeof data.error === "string" && data.error.trim()
            ? data.error
            : fallback;
    }

    // CONTROLS: Handles show panel behavior for note study tools.
    function showPanel(action) {
        dialog.classList.toggle("is-chat-drawer", action === "ask");
        summaryPanel.hidden = action !== "summary";
        flashcardsPanel.hidden = action !== "flashcards";
        askPanel.hidden = action !== "ask";
        title.textContent = action === "summary"
            ? "Document summary"
            : action === "flashcards" ? "Study flashcards" : "Ask AI";
    }

    // CONTROLS: Handles add chat message behavior for note study tools.
    function addChatMessage(role, content, className = "") {
        // CONTROLS: Keeps track of the message.
        const message = document.createElement("p");
        message.className = `note-ai-chat-message ${role} ${className}`.trim();
        message.textContent = content;
        chatHistory.appendChild(message);
        chatHistory.scrollTop = chatHistory.scrollHeight;
    }

    // CONTROLS: Handles render history behavior for note study tools.
    function renderHistory(noteId) {
        chatHistory.replaceChildren();
        for (const message of histories.get(noteId) || []) {
            addChatMessage(message.role, message.content);
        }
    }

    // CONTROLS: Handles render flashcards behavior for note study tools.
    function renderFlashcards(cards) {
        flashcardsContainer.replaceChildren();
        // CONTROLS: Handles this browser interaction for note study tools.
        cards.forEach((card, index) => {
            // CONTROLS: Keeps track of the button.
            const button = document.createElement("button");
            button.className = "note-ai-flashcard";
            button.type = "button";
            button.setAttribute("aria-pressed", "false");
            // CONTROLS: Keeps track of the label.
            const label = document.createElement("span");
            label.className = "note-ai-card-index";
            label.textContent = `Card ${index + 1}`;
            // CONTROLS: Keeps track of the content.
            const content = document.createElement("span");
            content.className = "note-ai-card-content";
            const question = card.question || card.front;
            const answer = card.answer || card.back;
            content.textContent = question;
            button.append(label, content);
            // CONTROLS: Handles the click event for note study tools.
            button.addEventListener("click", () => {
                // CONTROLS: Keeps track of the flipped.
                const flipped = button.getAttribute("aria-pressed") !== "true";
                button.setAttribute("aria-pressed", String(flipped));
                content.textContent = flipped ? answer : question;
                button.classList.toggle("is-flipped", flipped);
            });
            flashcardsContainer.appendChild(button);
        });
    }

    // CONTROLS: Handles run action behavior for note study tools.
    async function runAction(noteId, action, trigger) {
        activeNoteId = String(noteId);
        // CONTROLS: Keeps track of the note title.
        const noteTitle = trigger.dataset.noteTitle || "Selected note";
        documentTitle.textContent = noteTitle;
        showPanel(action);
        status.textContent = "";
        if (action === "ask") {
            renderHistory(activeNoteId);
            questionInput.focus();
            return;
        }

        // CONTROLS: Keeps track of the endpoint.
        const endpoint = `/api/notes/${encodeURIComponent(activeNoteId)}/${action}`;
        trigger.disabled = true;
        status.textContent = action === "summary"
            ? "Preparing the summary..."
            : "Preparing the flashcards...";
        try {
            // CONTROLS: Keeps track of the response.
            const response = await fetch(endpoint, { method: "POST" });
            // CONTROLS: Keeps track of the data.
            const data = await readResponse(response);
            if (!response.ok) {
                throw new Error(responseError(
                    data,
                    "AI study tools are temporarily unavailable. Please try again."
                ));
            }
            if (action === "summary") {
                if (typeof data.summary !== "string") {
                    throw new Error("The summary could not be loaded. Please try again.");
                }
                summaryText.textContent = data.summary;
                status.textContent = data.cached ? "Loaded saved summary." : "";
            } else {
                if (!Array.isArray(data.flashcards)) {
                    throw new Error("The flashcards could not be loaded. Please try again.");
                }
                renderFlashcards(data.flashcards);
                status.textContent = data.cached ? "Loaded saved flashcards." : "";
            }
        } catch (error) {
            status.textContent = error.message;
        } finally {
            trigger.disabled = false;
        }
    }

    // CONTROLS: Handles the click event for note study tools.
    document.addEventListener("click", (event) => {
        // CONTROLS: Keeps track of the trigger.
        const trigger = event.target.closest("[data-ai-action][data-note-id]");
        if (!trigger) return;
        if (!dialog.open) dialog.showModal();
        runAction(trigger.dataset.noteId, trigger.dataset.aiAction, trigger);
    });

    // CONTROLS: Handles the click event for note study tools.
    document.getElementById("closeNoteAiDialog").addEventListener("click", () => {
        dialog.close();
    });

    // CONTROLS: Handles the submit event for note study tools.
    chatForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        // CONTROLS: Keeps track of the question.
        const question = questionInput.value.trim();
        if (!question || activeNoteId === null) return;

        // CONTROLS: Keeps track of the history.
        const history = histories.get(activeNoteId) || [];
        addChatMessage("user", question);
        status.textContent = "Thinking...";
        sendButton.disabled = true;
        questionInput.disabled = true;
        try {
            // CONTROLS: Keeps track of the response.
            const response = await fetch(`/api/notes/${encodeURIComponent(activeNoteId)}/ask`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ question, history })
            });
            // CONTROLS: Keeps track of the data.
            const data = await readResponse(response);
            if (!response.ok) {
                throw new Error(responseError(
                    data,
                    "AI study tools are temporarily unavailable. Please try again."
                ));
            }
            if (typeof data.answer !== "string") {
                throw new Error("The answer could not be loaded. Please try again.");
            }
            // CONTROLS: Keeps track of the updated history.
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
