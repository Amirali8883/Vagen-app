(function () {
    const config = window.chatConfig;
    const messages = document.getElementById("messages");
    const form = document.getElementById("message-form");
    const input = document.getElementById("message");
    const error = document.getElementById("chat-error");
    const socket = io();

    function showError(message) {
        error.textContent = message;
        error.hidden = false;
    }

    function renderMessage(message, live = false) {
        const item = document.createElement("p");
        item.className = `dm-message ${message.sender_id === config.currentUsername ? "sent" : "received"}`;
        item.textContent = message.content;
        item.toggleAttribute("data-live", live);
        messages.appendChild(item);
    }

    fetch(config.historyUrl)
        .then(response => {
            if (!response.ok) {
                throw new Error("Kunne ikke hente meldinger.");
            }
            return response.json();
        })
        .then(history => history.forEach(message => renderMessage(message)))
        .catch(loadError => showError(loadError.message));

    socket.on("connect", function () {
        socket.emit("join_room", {
            recipient_id: config.recipientUsername
        });
    });

    socket.on("private_message", message => renderMessage(message, true));
    socket.on("chat_error", data => showError(data.message));

    form.addEventListener("submit", function (event) {
        event.preventDefault();
        const content = input.value.trim();
        if (!content) {
            return;
        }

        socket.emit("send_private_message", {
            recipient_id: config.recipientUsername,
            content: content
        });
        input.value = "";
    });
})();
