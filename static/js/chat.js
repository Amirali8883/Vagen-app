(() => {
    const config = window.chatConfig;
    const messages = document.getElementById("messages");
    const form = document.getElementById("message-form");
    const input = document.getElementById("message");
    const send = form.querySelector('[type="submit"]');
    const error = document.getElementById("chat-error");
    const entries = new Map();
    let historyLoaded = false;
    let connectionGeneration = 0;
    let sending = false;
    send.disabled = true;

    if (typeof io !== "function") {
        showError("Kunne ikke koble til chatten. Last inn siden på nytt.");
        return;
    }
    const socket = io({ auth: { csrf_token: config.csrfToken } });

    function showError(message) {
        error.textContent = message;
        error.hidden = false;
    }

    function insertMessage(message, live) {
        if (entries.has(message.id)) return;
        const item = document.createElement("p");
        item.className = `dm-message ${message.sender_id === config.currentId ? "sent" : "received"}`;
        item.textContent = message.content;
        item.toggleAttribute("data-live", live);
        const id = BigInt(message.id);
        const timestamp = Date.parse(message.timestamp);
        let next = null;
        for (let node = messages.lastElementChild; node; node = node.previousElementSibling) {
            const previous = entries.get(node.dataset.messageId);
            if (previous.timestamp < timestamp || (previous.timestamp === timestamp && previous.id < id)) break;
            next = node;
        }
        item.dataset.messageId = message.id;
        entries.set(message.id, { id, timestamp });
        messages.insertBefore(item, next);
    }

    async function loadHistory(generation) {
        try {
            const response = await fetch(config.historyUrl);
            if (generation !== connectionGeneration) return;
            if (!response.ok) throw new Error("Kunne ikke hente meldinger. Last inn siden på nytt.");
            const history = await response.json();
            if (generation !== connectionGeneration) return;
            history.forEach((message) => insertMessage(message, false));
            historyLoaded = true;
            send.disabled = sending;
            error.hidden = true;
        } catch (failure) {
            if (generation === connectionGeneration) showError(failure.message);
        }
    }

    socket.on("connect", () => {
        const generation = ++connectionGeneration;
        socket.timeout(6000).emit("join_room", { recipient_id: config.recipientId }, (failure, result) => {
            if (generation !== connectionGeneration) return;
            if (failure || !result?.ok) {
                showError("Kunne ikke åpne samtalen. Last inn siden på nytt.");
                return;
            }
            loadHistory(generation);
        });
    });
    socket.on("disconnect", () => {
        connectionGeneration++;
        historyLoaded = false;
        send.disabled = true;
        showError("Frakoblet. Last inn siden på nytt hvis chatten ikke kobler til igjen.");
    });
    socket.on("connect_error", () => showError("Kunne ikke koble til chatten. Logg inn på nytt hvis økten er utløpt."));
    socket.on("private_message", (message) => insertMessage(message, true));
    socket.on("chat_error", (data) => showError(data.message));

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const content = input.value.trim();
        if (!content || !historyLoaded || !socket.connected || sending) return;
        sending = true;
        send.disabled = true;
        socket.timeout(6000).emit("send_private_message", { recipient_id: config.recipientId, content }, (failure, result) => {
            sending = false;
            send.disabled = !historyLoaded || !socket.connected;
            if (failure) {
                showError("Kunne ikke bekrefte at meldingen ble sendt. Kontroller samtalen før du prøver igjen.");
            } else if (result?.ok) {
                if (input.value.trim() === content) input.value = "";
                error.hidden = true;
            }
        });
    });
})();
