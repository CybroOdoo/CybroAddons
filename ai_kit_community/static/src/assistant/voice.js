import { _t } from "@web/core/l10n/translation";

export const TRANSCRIBE_URL = "/ai_kit_community/transcribe";
export const SPEECH_URL = "/ai_kit_community/speech";

/**
 * Start recording from the microphone.
 *
 * @returns {Promise<{ stop: () => Promise<Blob> }>}
 */
export async function recordAudio() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const recorder = new MediaRecorder(stream);
    const chunks = [];
    recorder.addEventListener("dataavailable", (ev) => chunks.push(ev.data));
    recorder.start();
    return {
        stop: () =>
            new Promise((resolve) => {
                recorder.addEventListener("stop", () => {
                    for (const track of stream.getTracks()) {
                        track.stop();
                    }
                    resolve(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }));
                });
                recorder.stop();
            }),
    };
}

function form(fields) {
    const body = new FormData();
    body.append("csrf_token", odoo.csrf_token);
    for (const [name, value] of Object.entries(fields)) {
        body.append(name, ...[].concat(value));
    }
    return body;
}

/**
 * @param {Blob} blob recorded audio
 * @returns {Promise<string>} what was said
 */
export async function transcribe(blob) {
    const extension = blob.type.includes("mp4") ? "mp4" : blob.type.includes("ogg") ? "ogg" : "webm";
    const response = await window.fetch(TRANSCRIBE_URL, {
        method: "POST",
        body: form({ audio: [blob, `dictation.${extension}`] }),
    });
    const result = await response.json().catch(() => null);
    if (!response.ok || !result || result.error) {
        throw new Error(result?.error || _t("The recording could not be transcribed."));
    }
    return result.text || "";
}

function speakInBrowser(text, onEnd) {
    if (!("speechSynthesis" in window)) {
        throw new Error(_t("This browser cannot read text aloud."));
    }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.addEventListener("end", onEnd);
    utterance.addEventListener("error", onEnd);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
    return { stop: () => window.speechSynthesis.cancel() };
}

/**
 * Read a text aloud with the configured model, or with the browser's own
 * voice when the server has none (it then answers 204 and nothing was sent
 * to a provider).
 *
 * @param {string} text
 * @param {Function} onEnd called when the reading is over
 * @returns {Promise<{ stop: Function }>}
 */
export async function readAloud(text, onEnd) {
    const response = await window.fetch(SPEECH_URL, { method: "POST", body: form({ text }) });
    if (response.status === 204) {
        return speakInBrowser(text, onEnd);
    }
    if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.error || _t("This answer could not be read aloud."));
    }
    const url = URL.createObjectURL(await response.blob());
    const audio = new Audio(url);
    const finish = () => {
        URL.revokeObjectURL(url);
        onEnd();
    };
    audio.addEventListener("ended", finish);
    audio.addEventListener("error", finish);
    try {
        await audio.play();
    } catch {
        // The browser refused to play, for example because nothing was clicked yet.
        finish();
        throw new Error(_t("This answer could not be read aloud."));
    }
    return {
        stop: () => {
            audio.pause();
            finish();
        },
    };
}
