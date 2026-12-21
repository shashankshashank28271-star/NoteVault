// Browser interactions for NoteVault note study tools.
(() => {
    const dialog = document.getElementById("noteAiDialog");
    if (!dialog) return;

    const title = document.getElementById("noteAiTitle");
    const documentTitle = document.getElementById("noteAiDocumentTitle");
    const status = document.getElementById("noteAiStatus");
    const summaryPanel = document.getElementById("noteAiSummaryPanel");
    const summaryContainer = document.getElementById("noteAiSummaryText");
    const flashcardsPanel = document.getElementById("noteAiFlashcardsPanel");
    const flashcardsContainer = document.getElementById("noteAiFlashcards");
    const askPanel = document.getElementById("noteAiAskPanel");
    const chatHistory = document.getElementById("noteAiChatHistory");
    const chatForm = document.getElementById("noteAiChatForm");
    const questionInput = document.getElementById("noteAiQuestion");
    const sendButton = document.getElementById("noteAiSend");
    const mindMapPanel = document.getElementById("noteAiMindMapPanel");
    const mindMapSvg = document.getElementById("noteAiMindMap");
    const downloadMindMapButton = document.getElementById("downloadNoteAiMindMap");
    const printMindMapButton = document.getElementById("printNoteAiMindMap");
    const downloadSummaryButton = document.getElementById("downloadNoteAiSummary");
    const downloadFlashcardsButton = document.getElementById("downloadNoteAiFlashcards");
    const downloadChatButton = document.getElementById("downloadNoteAiChat");
    const shuffleCardsButton = document.getElementById("noteAiShuffleCards");
    const closeDialogButton = document.getElementById("closeNoteAiDialog");
    if ([
        title,
        documentTitle,
        status,
        summaryPanel,
        summaryContainer,
        flashcardsPanel,
        flashcardsContainer,
        askPanel,
        chatHistory,
        chatForm,
        questionInput,
        sendButton,
        mindMapPanel,
        mindMapSvg,
        downloadMindMapButton,
        printMindMapButton,
        downloadSummaryButton,
        downloadFlashcardsButton,
        downloadChatButton,
        shuffleCardsButton,
        closeDialogButton
    ].some((element) => !element)) return;
    const histories = new Map();
    const drawerActions = [...dialog.querySelectorAll("[data-ai-action]")];
    let aiProgressTimer = 0;
    let activeNoteId = null;
    let activeNoteContext = null;
    let flashcardDeck = [];
    let summaryText = "";
    function setAiLoading(isLoading) {
        status.classList.toggle("is-loading", isLoading);
        status.setAttribute("aria-busy", String(isLoading));
        const progressBar = document.querySelector(".page-progress");
        window.clearTimeout(aiProgressTimer);
        if (isLoading) {
            document.body.classList.add("is-ai-loading");
            progressBar?.classList.remove("is-finishing");
        } else if (document.body.classList.contains("is-ai-loading")) {
            progressBar?.classList.add("is-finishing");
            const reduceMotion = document.documentElement.dataset.motion === "reduced";
            aiProgressTimer = window.setTimeout(() => {
                document.body.classList.remove("is-ai-loading");
                progressBar?.classList.remove("is-finishing");
            }, reduceMotion ? 0 : 180);
        }
    }

    function printPanel(className) {
        document.body.classList.add(className);
        const clearPrintState = () => document.body.classList.remove(className);
        window.addEventListener("afterprint", clearPrintState, { once: true });
        window.setTimeout(clearPrintState, 60000);
        window.print();
    }

    function downloadTextFile(fileName, text) {
        const content = String(text || "").trim();
        if (!content) {
            status.textContent = "There is no generated material to download yet.";
            return;
        }
        const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
        const objectUrl = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = objectUrl;
        link.download = fileName;
        document.body.append(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    }

    function noteFileName(suffix) {
        const noteTitle = documentTitle.textContent || "NoteVault study material";
        const safeTitle = noteTitle.toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-|-$/g, "");
        return `${safeTitle || "notevault-study-material"}-${suffix}.txt`;
    }

    const toolTitles = {
        summary: "Document summary",
        flashcards: "Study flashcards",
        ask: "Ask AI",
        "mind-map": "Mind Map"
    };
    const toolEndpoints = {
        summary: "summary",
        flashcards: "flashcards",
        ask: "ask",
        "mind-map": "mind-map"
    };

    async function readResponse(response) {
        try {
            const data = await response.json();
            return data && typeof data === "object" ? data : {};
        } catch {
            return {};
        }
    }

    async function requestAi(url, options = {}, timeoutMs = 18000) {
        if (!window.AbortController) return fetch(url, options);
        const controller = new AbortController();
        const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
        try {
            return await fetch(url, { ...options, signal: controller.signal });
        } catch (error) {
            if (error.name === "AbortError") {
                throw new Error("The AI request took too long. Please try again.");
            }
            if (error instanceof TypeError) {
                throw new Error("Could not reach the AI service. Check your connection and try again.");
            }
            throw error;
        } finally {
            window.clearTimeout(timeout);
        }
    }

    function responseError(data, fallback) {
        return typeof data.error === "string" && data.error.trim()
            ? data.error
            : fallback;
    }

    const superscripts = {
        "0": "\u2070", "1": "\u00B9", "2": "\u00B2", "3": "\u00B3",
        "4": "\u2074", "5": "\u2075", "6": "\u2076", "7": "\u2077",
        "8": "\u2078", "9": "\u2079", "+": "\u207A", "-": "\u207B",
        "=": "\u207C", "(": "\u207D", ")": "\u207E", "n": "\u207F",
        "i": "\u2071"
    };
    const subscripts = {
        "0": "\u2080", "1": "\u2081", "2": "\u2082", "3": "\u2083",
        "4": "\u2084", "5": "\u2085", "6": "\u2086", "7": "\u2087",
        "8": "\u2088", "9": "\u2089", "+": "\u208A", "-": "\u208B",
        "=": "\u208C", "(": "\u208D", ")": "\u208E", "a": "\u2090",
        "e": "\u2091", "h": "\u2095", "i": "\u1D62", "j": "\u2C7C",
        "k": "\u2096", "l": "\u2097", "m": "\u2098", "n": "\u2099",
        "o": "\u2092", "p": "\u209A", "r": "\u1D63", "s": "\u209B",
        "t": "\u209C", "u": "\u1D64", "v": "\u1D65", "x": "\u2093"
    };
    const greekSymbols = {
        alpha: "\u03B1", beta: "\u03B2", gamma: "\u03B3", delta: "\u03B4",
        Delta: "\u0394", epsilon: "\u03B5", theta: "\u03B8", lambda: "\u03BB",
        mu: "\u03BC", pi: "\u03C0", rho: "\u03C1", sigma: "\u03C3",
        Sigma: "\u03A3", tau: "\u03C4", phi: "\u03C6", omega: "\u03C9",
        Omega: "\u03A9", zeta: "\u03B6", eta: "\u03B7", iota: "\u03B9",
        kappa: "\u03BA", nu: "\u03BD", xi: "\u03BE", upsilon: "\u03C5",
        chi: "\u03C7", psi: "\u03C8", Gamma: "\u0393", Theta: "\u0398",
        Lambda: "\u039B", Xi: "\u039E", Pi: "\u03A0", Phi: "\u03A6",
        Psi: "\u03A8"
    };

    function scriptText(value, table) {
        return [...value].map((character) => table[character] || character).join("");
    }

    function convertMath(value) {
        const fractions = {
            "1/2": "\u00BD", "1/3": "\u2153", "2/3": "\u2154",
            "1/4": "\u00BC", "3/4": "\u00BE", "1/5": "\u2155",
            "2/5": "\u2156", "3/5": "\u2157", "4/5": "\u2158"
        };
        let text = String(value)
            .replace(/\\\(([\s\S]*?)\\\)|\\\[([\s\S]*?)\\\]/g, (_, inline, block) => inline || block)
            .replace(/\$([^$]+)\$/g, "$1");
        text = text.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, (_, numerator, denominator) => (
            fractions[`${numerator}/${denominator}`]
                || `${scriptText(numerator, superscripts)}\u2044${scriptText(denominator, subscripts)}`
        ));
        text = text.replace(/\\sqrt\{([^{}]+)\}/g, "\u221A($1)");
        text = text.replace(/\\(?:mathrm|text)\{([^{}]+)\}/g, "$1");
        for (const [command, symbol] of Object.entries(greekSymbols)) {
            text = text.replace(new RegExp(`\\\\${command}\\b`, "g"), symbol);
        }
        const replacements = [
            [/\\(?:rightarrow|to)\b/g, "\u2192"],
            [/\\(?:leftarrow|gets)\b/g, "\u2190"],
            [/\\leftrightarrow\b/g, "\u2194"],
            [/\\Rightarrow\b/g, "\u21D2"],
            [/\\Leftrightarrow\b/g, "\u21D4"],
            [/\\infty\b/g, "\u221E"],
            [/\\int\b/g, "\u222B"],
            [/\\sum\b/g, "\u2211"],
            [/\\prod\b/g, "\u220F"],
            [/\\times\b/g, "\u00D7"],
            [/\\cdot\b/g, "\u00B7"],
            [/\\pm\b/g, "\u00B1"],
            [/\\neq\b/g, "\u2260"],
            [/\\leq?\b/g, "\u2264"],
            [/\\geq?\b/g, "\u2265"],
            [/\\approx\b/g, "\u2248"],
            [/\\degree\b/g, "\u00B0"],
            [/\\partial\b/g, "\u2202"],
            [/\\(?:ln|log|sin|cos|tan)\b/g, (match) => match.slice(1)]
        ];
        for (const [pattern, symbol] of replacements) text = text.replace(pattern, symbol);
        return text
            .replace(/\^\{([^{}]+)\}/g, (_, value) => scriptText(value, superscripts))
            .replace(/_\{([^{}]+)\}/g, (_, value) => scriptText(value, subscripts))
            .replace(/\^([0-9+\-=()ni])/g, (_, value) => scriptText(value, superscripts))
            .replace(/_([0-9+\-=()a-z])/g, (_, value) => scriptText(value, subscripts))
            .replace(/\\([{}])/g, "$1");
    }

    function appendInline(parent, source) {
        const inlinePattern = /(`[^`]+`|\$[^$]+\$|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]|\*\*.+?\*\*|__.+?__|\*[^*\n]+\*|_[^_\n]+_)/g;
        let cursor = 0;
        let match;
        while ((match = inlinePattern.exec(source)) !== null) {
            if (match.index > cursor) {
                parent.append(document.createTextNode(convertMath(source.slice(cursor, match.index))));
            }
            const token = match[0];
            if (token.startsWith("`")) {
                const code = document.createElement("code");
                code.textContent = token.slice(1, -1);
                parent.append(code);
            } else if (
                token.startsWith("$")
                || token.startsWith("\\(")
                || token.startsWith("\\[")
            ) {
                const math = document.createElement("span");
                math.className = "note-ai-math";
                math.textContent = convertMath(token);
                parent.append(math);
            } else {
                const strong = token.startsWith("**") || token.startsWith("__");
                const wrapper = document.createElement(strong ? "strong" : "em");
                const delimiterSize = strong ? 2 : 1;
                appendInline(wrapper, token.slice(delimiterSize, -delimiterSize));
                parent.append(wrapper);
            }
            cursor = inlinePattern.lastIndex;
        }
        if (cursor < source.length) {
            parent.append(document.createTextNode(convertMath(source.slice(cursor))));
        }
    }

    function renderMarkdown(container, value) {
        container.replaceChildren();
        const lines = String(value || "").replace(/\r\n?/g, "\n").split("\n");
        let index = 0;
        while (index < lines.length) {
            if (!lines[index].trim()) {
                index += 1;
                continue;
            }
            if (/^\s*```/.test(lines[index])) {
                index += 1;
                const codeLines = [];
                while (index < lines.length && !/^\s*```/.test(lines[index])) {
                    codeLines.push(lines[index]);
                    index += 1;
                }
                index += index < lines.length ? 1 : 0;
                const pre = document.createElement("pre");
                const code = document.createElement("code");
                code.textContent = codeLines.join("\n");
                pre.append(code);
                container.append(pre);
                continue;
            }
            const heading = lines[index].match(/^\s{0,3}(#{1,6})\s+(.+)$/);
            if (heading) {
                const element = document.createElement(`h${heading[1].length}`);
                appendInline(element, heading[2]);
                container.append(element);
                index += 1;
                continue;
            }
            const listMatch = lines[index].match(/^\s*(?:[-*+]\s+|\d+[.)]\s+)/);
            if (listMatch) {
                const ordered = /^\s*\d+[.)]\s+/.test(lines[index]);
                const list = document.createElement(ordered ? "ol" : "ul");
                while (index < lines.length) {
                    const item = lines[index].match(/^\s*(?:[-*+]\s+|\d+[.)]\s+)(.+)$/);
                    if (!item || /^\s*\d+[.)]\s+/.test(lines[index]) !== ordered) break;
                    const listItem = document.createElement("li");
                    appendInline(listItem, item[1]);
                    list.append(listItem);
                    index += 1;
                }
                container.append(list);
                continue;
            }
            const paragraphLines = [];
            while (
                index < lines.length
                && lines[index].trim()
                && !/^\s*```/.test(lines[index])
                && !/^\s{0,3}#{1,6}\s+/.test(lines[index])
                && !/^\s*(?:[-*+]\s+|\d+[.)]\s+)/.test(lines[index])
            ) {
                paragraphLines.push(lines[index].trim());
                index += 1;
            }
            const paragraph = document.createElement("p");
            appendInline(paragraph, paragraphLines.join(" "));
            container.append(paragraph);
        }
    }

    function showPanel(action) {
        dialog.classList.toggle("is-chat-drawer", action === "ask");
        summaryPanel.hidden = action !== "summary";
        flashcardsPanel.hidden = action !== "flashcards";
        askPanel.hidden = action !== "ask";
        mindMapPanel.hidden = action !== "mind-map";
        title.textContent = toolTitles[action] || "Study tools";
        for (const trigger of drawerActions) {
            const selected = trigger.dataset.aiAction === action;
            trigger.setAttribute("aria-pressed", String(selected));
            trigger.classList.toggle("is-active", selected);
        }
    }

    function addChatMessage(role, content, className = "") {
        const message = document.createElement("div");
        message.className = `note-ai-chat-message ${role} ${className}`.trim();
        if (role === "assistant" && className !== "is-error") {
            renderMarkdown(message, content);
            const copyButton = document.createElement("button");
            copyButton.className = "note-ai-copy-button note-ai-message-copy";
            copyButton.type = "button";
            copyButton.dataset.copyText = content;
            copyButton.textContent = "Copy";
            copyButton.setAttribute("aria-label", "Copy AI response");
            message.append(copyButton);
        } else {
            message.textContent = content;
        }
        chatHistory.append(message);
        chatHistory.scrollTop = chatHistory.scrollHeight;
    }

    function renderHistory(noteId) {
        chatHistory.replaceChildren();
        const history = histories.get(noteId) || [];
        for (const message of history) {
            addChatMessage(message.role, message.content);
        }
        downloadChatButton.disabled = history.length === 0;
    }

    function renderFlashcardList() {
        flashcardsContainer.replaceChildren();
        flashcardDeck.forEach((card, cardIndex) => {
            const flipCard = document.createElement("div");
            flipCard.className = "note-ai-flip-card";
            flipCard.setAttribute("role", "button");
            flipCard.setAttribute("tabindex", "0");
            flipCard.setAttribute("aria-pressed", "false");
            flipCard.setAttribute(
                "aria-label",
                `Flashcard ${cardIndex + 1}. Tap to reveal answer.`,
            );
            const inner = document.createElement("div");
            inner.className = "note-ai-flip-card-inner";
            const front = document.createElement("div");
            front.className = "note-ai-flip-face note-ai-flip-front";
            const number = document.createElement("span");
            number.className = "note-ai-card-index";
            number.textContent = `QUESTION ${cardIndex + 1}`;
            const question = document.createElement("div");
            question.className = "note-ai-flip-copy";
            renderMarkdown(question, card.question || card.front || "");
            const instruction = document.createElement("span");
            instruction.className = "note-ai-flip-hint";
            instruction.textContent = "Tap to reveal answer";
            front.append(number, question, instruction);

            const back = document.createElement("div");
            back.className = "note-ai-flip-face note-ai-flip-back";
            const answerLabel = document.createElement("span");
            answerLabel.className = "note-ai-card-index";
            answerLabel.textContent = "ANSWER";
            const answer = document.createElement("div");
            answer.className = "note-ai-flip-copy";
            renderMarkdown(answer, card.answer || card.back || "");
            back.append(answerLabel, answer);
            inner.append(front, back);
            flipCard.append(inner);

            const flip = () => {
                const flipped = flipCard.getAttribute("aria-pressed") !== "true";
                flipCard.setAttribute("aria-pressed", String(flipped));
                flipCard.setAttribute(
                    "aria-label",
                    flipped
                        ? `Flashcard ${cardIndex + 1} answer. Tap to show question.`
                        : `Flashcard ${cardIndex + 1}. Tap to reveal answer.`,
                );
                flipCard.classList.toggle("is-flipped", flipped);
            };
            flipCard.addEventListener("click", flip);
            flipCard.addEventListener("keydown", (event) => {
                if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    flip();
                }
            });
            flashcardsContainer.append(flipCard);
        });
        shuffleCardsButton.disabled = flashcardDeck.length < 2;
    }

    function renderFlashcards(cards) {
        flashcardDeck = cards.slice();
        downloadFlashcardsButton.disabled = flashcardDeck.length === 0;
        renderFlashcardList();
    }

    function downloadFlashcards() {
        const content = flashcardDeck.map((card, index) => {
            const front = card.question || card.front || "";
            const back = card.answer || card.back || "";
            return `${index + 1}. Front: ${front}\n   Back: ${back}`;
        }).join("\n\n");
        downloadTextFile(noteFileName("flashcards"), content);
        if (content.trim()) status.textContent = "Flashcards downloaded.";
    }

    function downloadChatTranscript() {
        const history = activeNoteId ? histories.get(activeNoteId) || [] : [];
        const content = history.map((message) => (
            `${message.role === "user" ? "You" : "Ask AI"}:\n${message.content}`
        )).join("\n\n");
        downloadTextFile(noteFileName("qa-transcript"), content);
        if (content.trim()) status.textContent = "Q&A transcript downloaded.";
    }

    function shuffleCards() {
        for (let index = flashcardDeck.length - 1; index > 0; index -= 1) {
            const randomIndex = Math.floor(Math.random() * (index + 1));
            [flashcardDeck[index], flashcardDeck[randomIndex]] = [
                flashcardDeck[randomIndex],
                flashcardDeck[index]
            ];
        }
        renderFlashcardList();
    }

    const svgNamespace = "http://www.w3.org/2000/svg";
    const mapPalette = ["#64819A", "#497D7A", "#9A8756", "#7891A3", "#5B7A78", "#8292A0"];

    function createSvgElement(tag, attributes = {}) {
        const element = document.createElementNS(svgNamespace, tag);
        for (const [name, value] of Object.entries(attributes)) {
            element.setAttribute(name, String(value));
        }
        return element;
    }

    function addSvgText(parent, text, x, y, options = {}) {
        const element = createSvgElement("text", {
            x,
            y,
            fill: options.fill || "#102B50",
            "font-size": options.size || 16,
            "font-weight": options.weight || 500,
            "text-anchor": options.anchor || "start",
            "font-family": "Inter, Arial, sans-serif"
        });
        element.textContent = convertMath(text);
        parent.append(element);
        return element;
    }

    function wrapText(value, maxLength) {
        const words = convertMath(value).split(/\s+/);
        const lines = [];
        let line = "";
        for (const word of words) {
            const nextLine = line ? `${line} ${word}` : word;
            if (nextLine.length > maxLength && line) {
                lines.push(line);
                line = word;
            } else {
                line = nextLine;
            }
        }
        if (line) lines.push(line);
        return lines;
    }

    function renderMindMap(map) {
        mindMapSvg.replaceChildren();
        mindMapSvg.setAttribute("xmlns", svgNamespace);
        mindMapSvg.setAttribute("width", "210mm");
        mindMapSvg.setAttribute("height", "297mm");
        mindMapSvg.setAttribute("viewBox", "0 0 840 1188");
        mindMapSvg.setAttribute("aria-label", `Mind map: ${map.title}`);
        mindMapSvg.append(createSvgElement("rect", {
            x: 0, y: 0, width: 840, height: 1188, fill: "#F7F5EE"
        }));
        mindMapSvg.append(createSvgElement("rect", {
            x: 18, y: 18, width: 804, height: 1152, rx: 24,
            fill: "none", stroke: "#AEBBC5", "stroke-width": 2
        }));
        addSvgText(mindMapSvg, "NOTEVAULT  /  MIND MAP", 420, 58, {
            fill: "#557187", size: 15, weight: 700, anchor: "middle"
        });

        const branches = map.branches.slice(0, 6);
        const positions = branches.map((branch, index) => {
            const column = index % 2;
            const row = Math.floor(index / 2);
            return {
                branch,
                x: column === 0 ? 24 : 436,
                y: 280 + row * 282,
                width: 380,
                height: 260,
                color: mapPalette[index % mapPalette.length]
            };
        });

        for (const position of positions) {
            const targetX = position.x + position.width / 2;
            mindMapSvg.append(createSvgElement("path", {
                d: `M 420 212 C 420 242, ${targetX} ${position.y - 36}, ${targetX} ${position.y}`,
                fill: "none",
                stroke: position.color,
                "stroke-width": 4,
                "stroke-linecap": "round"
            }));
        }

        mindMapSvg.append(createSvgElement("rect", {
            x: 210, y: 106, width: 420, height: 106, rx: 24,
            fill: "#102B50"
        }));
        addSvgText(mindMapSvg, "CENTRAL TOPIC", 420, 137, {
            fill: "#DCE7EE", size: 13, weight: 700, anchor: "middle"
        });
        const titleLines = wrapText(map.title, 34).slice(0, 2);
        titleLines.forEach((line, index) => {
            addSvgText(mindMapSvg, line, 420, 170 + index * 24, {
                fill: "#FFFFFF", size: 21, weight: 700, anchor: "middle"
            });
        });

        positions.forEach((position, index) => {
            mindMapSvg.append(createSvgElement("rect", {
                x: position.x,
                y: position.y,
                width: position.width,
                height: position.height,
                rx: 18,
                fill: "#FFFFFF",
                stroke: position.color,
                "stroke-width": 2
            }));
            mindMapSvg.append(createSvgElement("rect", {
                x: position.x,
                y: position.y,
                width: position.width,
                height: 10,
                rx: 5,
                fill: position.color
            }));
            const branchTitleLines = wrapText(
                `${String(index + 1).padStart(2, "0")}  ${position.branch.label}`,
                29
            ).slice(0, 2);
            branchTitleLines.forEach((line, titleLineIndex) => {
                addSvgText(
                    mindMapSvg,
                    line,
                    position.x + 22,
                    position.y + 42 + titleLineIndex * 22,
                    { fill: "#102B50", size: 18, weight: 700 }
                );
            });
            let lineY = position.y + (branchTitleLines.length > 1 ? 92 : 78);
            const contentLines = [];
            for (const item of position.branch.items.slice(0, 5)) {
                const itemLabel = typeof item === "string" ? item : item.label || "";
                const itemChildren = typeof item === "string" ? [] : item.items || [];
                for (const line of wrapText(`\u2022 ${itemLabel}`, 36)) {
                    contentLines.push(line);
                }
                for (const child of itemChildren.slice(0, 3)) {
                    for (const line of wrapText(`  ${child}`, 38)) {
                        contentLines.push(line);
                    }
                }
            }
            for (const line of contentLines.slice(0, 7)) {
                addSvgText(mindMapSvg, line, position.x + 24, lineY, {
                    fill: "#405B70", size: 15
                });
                lineY += 24;
            }
            if (contentLines.length > 7) {
                addSvgText(mindMapSvg, "\u2026", position.x + 24, lineY, {
                    fill: "#557187", size: 18
                });
            }
        });
        downloadMindMapButton.disabled = false;
        printMindMapButton.disabled = false;
    }

    async function downloadMindMap() {
        downloadMindMapButton.disabled = true;
        status.textContent = "Preparing your mind map PNG...";
        setAiLoading(true);
        let objectUrl = "";
        try {
            const svg = new XMLSerializer().serializeToString(mindMapSvg);
            objectUrl = URL.createObjectURL(
                new Blob([svg], { type: "image/svg+xml;charset=utf-8" })
            );
            const image = new Image();
            await new Promise((resolve, reject) => {
                image.onload = resolve;
                image.onerror = () => reject(new Error("Could not render the mind map image."));
                image.src = objectUrl;
            });
            const canvas = document.createElement("canvas");
            canvas.width = 2480;
            canvas.height = 3508;
            const context = canvas.getContext("2d");
            if (!context) throw new Error("Could not prepare the image download.");
            context.fillStyle = "#F7F5EE";
            context.fillRect(0, 0, canvas.width, canvas.height);
            context.drawImage(image, 0, 0, canvas.width, canvas.height);
            const png = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
            if (!png) throw new Error("Could not export the mind map. Please try again.");
            const link = document.createElement("a");
            const fileName = (mindMapSvg.getAttribute("aria-label") || "NoteVault mind map")
                .toLowerCase()
                .replace(/[^a-z0-9]+/g, "-")
                .replace(/^-|-$/g, "");
            link.href = URL.createObjectURL(png);
            link.download = `${fileName || "notevault-mind-map"}.png`;
            document.body.append(link);
            link.click();
            link.remove();
            window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
            status.textContent = "Mind map downloaded.";
        } catch (error) {
            status.textContent = error.message || "Could not download the mind map.";
        } finally {
            if (objectUrl) URL.revokeObjectURL(objectUrl);
            downloadMindMapButton.disabled = false;
            setAiLoading(false);
        }
    }

    function noteContextFromTrigger(trigger) {
        return {
            title: trigger.dataset.noteTitle || "",
            subject: trigger.dataset.noteSubject || "",
            module: trigger.dataset.noteModule || "",
            description: trigger.dataset.noteDescription || "",
            branch: trigger.dataset.noteBranch || "",
            semester: trigger.dataset.noteSemester || ""
        };
    }

    function noteRequestPayload(noteId) {
        const context = activeNoteContext || {};
        return {
            note_id: String(noteId || ""),
            title: context.title || "",
            subject: context.subject || "",
            module: context.module || "",
            branch: context.branch || "",
            semester: context.semester || "",
            note_context: context
        };
    }

    function updateDrawerActions(noteId, noteContext) {
        for (const trigger of drawerActions) {
            trigger.dataset.noteId = String(noteId);
            trigger.dataset.noteTitle = noteContext.title;
            trigger.dataset.noteSubject = noteContext.subject;
            trigger.dataset.noteModule = noteContext.module;
            trigger.dataset.noteDescription = noteContext.description;
            trigger.dataset.noteBranch = noteContext.branch;
            trigger.dataset.noteSemester = noteContext.semester;
        }
    }

    async function runAction(noteId, action, trigger) {
        if (!toolEndpoints[action]) return;
        activeNoteId = String(noteId || "").trim();
        if (!/^[1-9]\d*$/.test(activeNoteId)) {
            status.textContent = "This note has an invalid ID. Please reload the page.";
            window.noteVaultToast?.(status.textContent, "error");
            return;
        }
        activeNoteContext = noteContextFromTrigger(trigger);
        documentTitle.textContent = activeNoteContext.title || "Selected note";
        updateDrawerActions(activeNoteId, activeNoteContext);
        showPanel(action);
        status.textContent = "";
        setAiLoading(false);

        if (action === "ask") {
            renderHistory(activeNoteId);
            questionInput.focus();
            return;
        }

        const endpoint = `/api/notes/${encodeURIComponent(activeNoteId)}/${toolEndpoints[action]}`;
        trigger.disabled = true;
        trigger.setAttribute("aria-busy", "true");
        setAiLoading(true);
        status.textContent = action === "summary"
            ? "Summarizing your note..."
            : action === "flashcards"
                ? "Preparing the flashcards..."
                : "Building the mind map...";
        if (action === "summary") {
            summaryText = "";
            downloadSummaryButton.disabled = true;
            summaryContainer.replaceChildren();
        } else if (action === "flashcards") {
            flashcardDeck = [];
            downloadFlashcardsButton.disabled = true;
            renderFlashcardList();
        } else if (action === "mind-map") {
            mindMapSvg.replaceChildren();
            downloadMindMapButton.disabled = true;
            printMindMapButton.disabled = true;
        }
        try {
            const requestOptions = { method: "POST" };
            if (action === "flashcards") {
                requestOptions.headers = { "Content-Type": "application/json" };
                requestOptions.body = JSON.stringify(noteRequestPayload(activeNoteId));
            }
            const response = await requestAi(endpoint, requestOptions);
            const data = await readResponse(response);
            if (!response.ok) {
                const fallback = response.status === 429
                    ? "AI providers are busy. Please wait a moment and try again."
                    : response.status === 504
                        ? "The AI request took too long. Please try again."
                        : "AI study tools are temporarily unavailable. Please try again.";
                throw new Error(responseError(data, fallback));
            }
            if (action === "summary") {
                if (typeof data.summary !== "string" || !data.summary.trim()) {
                    throw new Error("The summary could not be loaded. Please try again.");
                }
                summaryText = data.summary.trim();
                renderMarkdown(summaryContainer, data.summary);
                downloadSummaryButton.disabled = false;
                status.textContent = data.cached ? "Loaded saved summary." : "Summary ready.";
            } else if (action === "flashcards") {
                if (!Array.isArray(data.flashcards)) {
                    throw new Error("The flashcards could not be loaded. Please try again.");
                }
                renderFlashcards(data.flashcards);
                status.textContent = data.cached ? "Loaded saved flashcards." : "";
            } else {
                const map = data.mind_map;
                if (
                    !map
                    || typeof map.title !== "string"
                    || !Array.isArray(map.branches)
                    || map.branches.length < 2
                ) {
                    throw new Error("The mind map could not be loaded. Please try again.");
                }
                renderMindMap(map);
                status.textContent = data.cached ? "Loaded saved mind map." : "";
            }
        } catch (error) {
            status.textContent = error.message || "AI study tools are temporarily unavailable.";
            window.noteVaultToast?.(status.textContent, "error");
        } finally {
            trigger.disabled = false;
            trigger.removeAttribute("aria-busy");
            setAiLoading(false);
        }
    }

    document.addEventListener("click", (event) => {
        const trigger = event.target.closest("[data-ai-action][data-note-id]");
        if (!trigger || !toolEndpoints[trigger.dataset.aiAction]) return;
        if (!dialog.open) {
            updateDrawerActions(
                trigger.dataset.noteId,
                noteContextFromTrigger(trigger),
            );
            dialog.showModal();
            document.body.classList.add("study-drawer-open");
        }
        runAction(trigger.dataset.noteId, trigger.dataset.aiAction, trigger);
    });

    closeDialogButton.addEventListener("click", () => {
        dialog.close();
    });
    dialog.addEventListener("close", () => {
        document.body.classList.remove("study-drawer-open");
    });
    dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
    });
    shuffleCardsButton.addEventListener("click", shuffleCards);
    downloadMindMapButton.addEventListener("click", downloadMindMap);
    downloadSummaryButton.addEventListener("click", () => {
        downloadTextFile(noteFileName("summary"), summaryText);
        if (summaryText) status.textContent = "Summary downloaded.";
    });
    downloadFlashcardsButton.addEventListener("click", downloadFlashcards);
    downloadChatButton.addEventListener("click", downloadChatTranscript);
    printMindMapButton.addEventListener("click", () => printPanel("printing-mind-map"));
    chatForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const question = questionInput.value.trim();
        if (!question || activeNoteId === null) return;

        const history = histories.get(activeNoteId) || [];
        addChatMessage("user", question);
        status.textContent = "Thinking...";
        setAiLoading(true);
        sendButton.disabled = true;
        sendButton.setAttribute("aria-busy", "true");
        questionInput.disabled = true;
        try {
            const response = await requestAi(
                `/api/notes/${encodeURIComponent(activeNoteId)}/ask`,
                {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        ...noteRequestPayload(activeNoteId),
                        question,
                        history
                    })
                }
            );
            const data = await readResponse(response);
            if (!response.ok) {
                const fallback = response.status === 429
                    ? "AI providers are busy. Please wait a moment and try again."
                    : response.status === 504
                        ? "The AI request took too long. Please try again."
                        : "AI study tools are temporarily unavailable. Please try again.";
                throw new Error(responseError(data, fallback));
            }
            if (typeof data.answer !== "string") {
                throw new Error("The answer could not be loaded. Please try again.");
            }
            const updatedHistory = [
                ...history,
                { role: "user", content: question },
                { role: "assistant", content: data.answer }
            ];
            histories.set(activeNoteId, updatedHistory);
            downloadChatButton.disabled = false;
            addChatMessage("assistant", data.answer);
            questionInput.value = "";
            status.textContent = "";
        } catch (error) {
            addChatMessage("assistant", error.message, "is-error");
            window.noteVaultToast?.(error.message || "The AI response could not be loaded.", "error");
        } finally {
            sendButton.disabled = false;
            sendButton.removeAttribute("aria-busy");
            questionInput.disabled = false;
            setAiLoading(false);
            status.textContent = "";
            questionInput.focus();
        }
    });
})();
