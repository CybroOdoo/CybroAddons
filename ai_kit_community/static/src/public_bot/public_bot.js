import { Component, onWillUnmount, proxy, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";

const POLL_DELAY = 5000;

/** Chat window for website visitors: a knowledge bot that always says it is an AI. */
export class PublicBot extends Component {
    static template = "ai_kit_community.PublicBot";

    props = useProps({
        botId: t.number(),
        name: t.string(),
    });

    inputRef = signal.ref();

    setup() {
        this.state = proxy({
            isOpen: false,
            isBusy: false,
            bot: null,
            token: null,
            mode: "bot",
            messages: [],
            draft: "",
            error: "",
            showHandoff: false,
            visitorName: "",
            visitorEmail: "",
        });
        this.pollTimer = null;
        this.isDestroyed = false;
        this.nextLocalKey = 1;
        onWillUnmount(() => {
            this.isDestroyed = true;
            this.stopPolling();
        });
    }

    messageKey(message) {
        return message.id || message.localKey;
    }

    lastId() {
        return this.state.messages.reduce((last, message) => Math.max(last, message.id || 0), 0);
    }

    roleLabel(message) {
        if (message.role === "visitor") {
            return _t("You");
        }
        return message.role === "operator" ? _t("Team") : this.state.bot?.name || this.props.name;
    }

    /** Add what the server returned; an error is shown instead and nothing is merged. */
    merge(result) {
        if (!result || result.error) {
            this.state.error = result?.error || _t("The chat is not available right now.");
            return false;
        }
        this.state.error = "";
        const known = new Set(this.state.messages.map((message) => message.id));
        for (const message of result.messages || []) {
            if (!known.has(message.id)) {
                this.state.messages.push(message);
            }
        }
        this.state.mode = result.state || this.state.mode;
        // A person's answers arrive on their own time: look for them only while one has the chat.
        if (this.state.mode === "human") {
            this.startPolling();
        } else {
            this.stopPolling();
        }
        return true;
    }

    async call(route, params) {
        this.state.isBusy = true;
        try {
            return await rpc(route, params);
        } catch {
            return { error: _t("The chat is not available right now.") };
        } finally {
            this.state.isBusy = false;
        }
    }

    async toggle() {
        this.state.isOpen = !this.state.isOpen;
        if (!this.state.isOpen || this.state.token || this.isStarting) {
            return;
        }
        this.isStarting = true;
        const result = await this.call("/ai_kit_community/bot/start", { bot_id: this.props.botId });
        this.isStarting = false;
        if (this.isDestroyed) {
            return;
        }
        if (result.error) {
            this.state.error = result.error;
            return;
        }
        this.state.token = result.token;
        this.state.bot = result.bot;
        // Wait for the input to be rendered before moving the focus into the window.
        requestAnimationFrame(() => this.inputRef()?.focus());
    }

    async send() {
        const text = this.state.draft.trim();
        if (!text || this.state.isBusy || !this.state.token) {
            return;
        }
        this.state.draft = "";
        // Cleared on the element too: the typed text may not have been rendered yet.
        const input = this.inputRef();
        if (input) {
            input.value = "";
        }
        const local = { id: 0, localKey: `local-${this.nextLocalKey++}`, role: "visitor", content: text, citations: [] };
        this.state.messages.push(local);
        const result = await this.call("/ai_kit_community/bot/message", {
            token: this.state.token,
            text,
            after: this.lastId(),
        });
        if (this.isDestroyed) {
            return;
        }
        this.state.messages.splice(
            this.state.messages.findIndex((message) => message.localKey === local.localKey),
            1
        );
        if (!this.merge(result)) {
            this.state.draft = text;
        }
    }

    onInput(ev) {
        this.state.draft = ev.target.value;
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.send();
        }
    }

    async requestPerson() {
        const result = await this.call("/ai_kit_community/bot/handoff", {
            token: this.state.token,
            name: this.state.visitorName,
            email: this.state.visitorEmail,
            after: this.lastId(),
        });
        if (!this.isDestroyed && this.merge(result)) {
            this.state.showHandoff = false;
        }
    }

    startPolling() {
        if (this.pollTimer || this.isDestroyed) {
            return;
        }
        // One request at a time: the next look is planned only when the previous one is back.
        this.pollTimer = setTimeout(async () => {
            if (this.state.isOpen && !this.state.isBusy) {
                const result = await rpc("/ai_kit_community/bot/poll", {
                    token: this.state.token,
                    after: this.lastId(),
                }).catch(() => null);
                if (this.isDestroyed) {
                    return;
                }
                if (result && !result.error) {
                    this.pollTimer = null;
                    this.merge(result);
                    return;
                }
            }
            this.pollTimer = null;
            if (this.state.mode === "human") {
                this.startPolling();
            }
        }, POLL_DELAY);
    }

    stopPolling() {
        clearTimeout(this.pollTimer);
        this.pollTimer = null;
    }
}
