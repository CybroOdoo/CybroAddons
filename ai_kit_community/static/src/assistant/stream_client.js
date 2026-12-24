
export const STREAM_URL = "/ai_kit_community/chat/stream";

/**
 * Send a chat turn and report each server event as it arrives.
 *
 * The server answers with newline-delimited JSON objects.
 *
 * @param {Object} payload
 * @param {{ onEvent: (event: Object) => void, signal?: AbortSignal }} options
 */
export async function streamChat(payload, { onEvent, signal }) {
    const body = new FormData();
    body.append("csrf_token", odoo.csrf_token);
    body.append("payload", JSON.stringify(payload));
    const response = await window.fetch(STREAM_URL, { method: "POST", body, signal });
    if (!response.ok || !response.body) {
        throw new Error(`Unexpected answer from the server (${response.status})`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const emit = (line) => {
        if (line.trim()) {
            onEvent(JSON.parse(line));
        }
    };
    for (;;) {
        const { done, value } = await reader.read();
        if (done) {
            break;
        }
        buffer += decoder.decode(value, { stream: true });
        let newline = buffer.indexOf("\n");
        while (newline >= 0) {
            emit(buffer.slice(0, newline));
            buffer = buffer.slice(newline + 1);
            newline = buffer.indexOf("\n");
        }
    }
    emit(buffer + decoder.decode());
}
