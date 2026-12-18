import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useBus, useService } from "@web/core/utils/hooks";
import { Component, onWillStart, proxy } from "@odoo/owl";
import { AiChatPanel } from "../chat_panel/chat_panel";

const USER_GROUP = "medico_ai.group_ai_chat_user";
const CHAT_ACTION = "medico_ai.ai_chat_action_client";
// the tag of the full screen chat, where the floating chat would show the same thing twice
const CHAT_ACTION_TAG = "medico_ai.chat";
const LAUNCHER_POS_KEY = "medico_ai.floating_chat_pos";
const WINDOW_POS_KEY = "medico_ai.floating_chat_window_pos";
const DEFAULT_LAUNCHER_POS = { right: 20, bottom: 75 };

function loadSavedPos(key, defaultPos) {
    try {
        const item = browser.localStorage.getItem(key);
        if (item) {
            const parsed = JSON.parse(item);
            if (typeof parsed.right === "number" && typeof parsed.bottom === "number") {
                return parsed;
            }
        }
    } catch {
        // ignore
    }
    return defaultPos;
}

/**
 * Floating chat: a button in the corner of every screen opening the assistant in
 * a small window over the screen, to ask about the records at hand without leaving
 * them. The window is the compact chat panel; once opened it stays mounted while
 * hidden, so a question being answered or a message being typed is kept.
 */
export class AiFloatingChat extends Component {
    static template = "medico_ai.FloatingChat";
    static components = { AiChatPanel };

    setup() {
        this.actionService = useService("action");
        this.state = proxy({
            isAllowed: false,
            isOpen: false,
            // the panel is mounted at the first opening only: the chat loads nothing until asked
            wasOpened: false,
            isChatScreen: false,
            isDragging: false,
            launcherPos: loadSavedPos(LAUNCHER_POS_KEY, DEFAULT_LAUNCHER_POS),
            windowPos: loadSavedPos(WINDOW_POS_KEY, null),
        });
        onWillStart(async () => {
            this.state.isAllowed = await user.hasGroup(USER_GROUP);
        });
        // the controller shown, set before this event (currentAction is a promise)
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.isChatScreen = this.actionService.currentController?.action.tag === CHAT_ACTION_TAG;
        });
    }

    get launcherStyle() {
        return `right: ${this.state.launcherPos.right}px; bottom: ${this.state.launcherPos.bottom}px;`;
    }

    get windowStyle() {
        const right = this.state.windowPos ? this.state.windowPos.right : this.state.launcherPos.right;
        const bottom = this.state.windowPos
            ? this.state.windowPos.bottom
            : this.state.launcherPos.bottom + 68;
        return `right: ${right}px; bottom: ${bottom}px;`;
    }

    onLauncherPointerDown(ev) {
        if (ev.button !== 0) return;
        const target = ev.currentTarget;
        target.setPointerCapture(ev.pointerId);
        const startX = ev.clientX;
        const startY = ev.clientY;
        const startRight = this.state.launcherPos.right;
        const startBottom = this.state.launcherPos.bottom;
        let isDragging = false;

        const onPointerMove = (moveEv) => {
            const deltaX = moveEv.clientX - startX;
            const deltaY = moveEv.clientY - startY;
            if (!isDragging && Math.hypot(deltaX, deltaY) > 4) {
                isDragging = true;
                this.state.isDragging = true;
            }
            if (isDragging) {
                const maxRight = Math.max(10, window.innerWidth - 65);
                const maxBottom = Math.max(10, window.innerHeight - 65);
                const right = Math.min(Math.max(10, startRight - deltaX), maxRight);
                const bottom = Math.min(Math.max(10, startBottom - deltaY), maxBottom);
                this.state.launcherPos = { right, bottom };
            }
        };

        const onPointerUp = (upEv) => {
            target.removeEventListener("pointermove", onPointerMove);
            target.removeEventListener("pointerup", onPointerUp);
            target.removeEventListener("pointercancel", onPointerUp);
            try {
                target.releasePointerCapture(upEv.pointerId);
            } catch {
                // ignore
            }
            if (isDragging) {
                this._justDragged = true;
                setTimeout(() => {
                    this._justDragged = false;
                }, 100);
                this.state.isDragging = false;
                browser.localStorage.setItem(LAUNCHER_POS_KEY, JSON.stringify(this.state.launcherPos));
            }
        };

        target.addEventListener("pointermove", onPointerMove);
        target.addEventListener("pointerup", onPointerUp);
        target.addEventListener("pointercancel", onPointerUp);
    }

    onWindowPointerDown(ev) {
        if (ev.button !== 0) return;
        // only drag from the header bar, not buttons or inputs
        const header = ev.target.closest(".o_ai_chat_header");
        if (!header || ev.target.closest("button, input, textarea, a, select, summary")) return;

        const target = ev.currentTarget;
        const startX = ev.clientX;
        const startY = ev.clientY;
        const currentRight = this.state.windowPos ? this.state.windowPos.right : this.state.launcherPos.right;
        const currentBottom = this.state.windowPos ? this.state.windowPos.bottom : this.state.launcherPos.bottom + 68;
        let isDragging = false;

        const onPointerMove = (moveEv) => {
            const deltaX = moveEv.clientX - startX;
            const deltaY = moveEv.clientY - startY;
            if (!isDragging && Math.hypot(deltaX, deltaY) > 4) {
                isDragging = true;
            }
            if (isDragging) {
                const maxRight = Math.max(10, window.innerWidth - 350);
                const maxBottom = Math.max(10, window.innerHeight - 200);
                const right = Math.min(Math.max(10, currentRight - deltaX), maxRight);
                const bottom = Math.min(Math.max(10, currentBottom - deltaY), maxBottom);
                this.state.windowPos = { right, bottom };
            }
        };

        const onPointerUp = () => {
            window.removeEventListener("pointermove", onPointerMove);
            window.removeEventListener("pointerup", onPointerUp);
            window.removeEventListener("pointercancel", onPointerUp);
            if (isDragging && this.state.windowPos) {
                browser.localStorage.setItem(WINDOW_POS_KEY, JSON.stringify(this.state.windowPos));
            }
        };

        window.addEventListener("pointermove", onPointerMove);
        window.addEventListener("pointerup", onPointerUp);
        window.addEventListener("pointercancel", onPointerUp);
    }

    onLauncherClick() {
        if (this._justDragged) {
            this._justDragged = false;
            return;
        }
        this.toggle();
    }

    toggle() {
        this.state.isOpen = !this.state.isOpen;
        this.state.wasOpened = true;
    }

    close() {
        this.state.isOpen = false;
    }

    /**
     * Go on in the full screen chat: it opens the conversation shown here, the last
     * one used.
     */
    expand() {
        this.close();
        this.actionService.doAction(CHAT_ACTION);
    }
}

registry.category("main_components").add("medico_ai.FloatingChat", { Component: AiFloatingChat });
