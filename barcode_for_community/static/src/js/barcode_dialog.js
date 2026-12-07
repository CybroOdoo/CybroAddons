/** @odoo-module */
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, onWillUnmount, proxy, signal, t, useProps } from "@odoo/owl";

export class BarcodeDialog extends Component {
    static template = "BarcodeDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function().optional(),
        title: t.string().optional(_t("Confirmation")),
        confirm: t.function().optional(),
        confirmLabel: t.string().optional(_t("Ok")),
        confirmClass: t.string().optional("btn-primary"),
        cancel: t.function().optional(),
        cancelLabel: t.string().optional(_t("Cancel")),
        facingMode: t.string().optional("environment"),
        ReadBarcode: t.function().optional(() => () => {}),
    });
    videoPreviewRef = signal.ref();
    modalRef = signal.ref();

    setup() {
        this.env.dialogData.dismiss = () => this._cancel();
        this.isProcess = false;
        this.sound = useService("barcodeSound");
        this.state = proxy({
            alert: "",
        });
        onWillUnmount(() => {
            try {
                Quagga.offDetected();
                Quagga.stop();
            } catch {
                // Quagga may already be stopped; ignore the error gracefully
            }
            this.stopStream();
        });
        onMounted(() => this.startScanner());
    }

    async startScanner() {
        const video = this.videoPreviewRef();
        if (!navigator.mediaDevices?.getUserMedia) {
            this.sound.Danger.play().catch(() => {});
            video?.remove();
            this.state.alert = _t(
                "Failed to detect webcam: MediaDevices API is not supported or the page is not served over HTTPS."
            );
            return;
        }
        const constraints = {
            video: {
                facingMode: this.props.facingMode,
            },
            audio: false,
        };
        try {
            this.stream = await navigator.mediaDevices.getUserMedia(constraints);
            if (video) {
                video.srcObject = this.stream;
                video.play().catch(() => {
                    // Autoplay blocked: the video element stays paused without user interaction
                });
            }
            Quagga.init(
                {
                    inputStream: {
                        name: "Live",
                        type: "LiveStream",
                        constraints: {
                            video: {
                                facingMode: this.props.facingMode,
                            },
                        },
                        numOfWorkers: navigator.hardwareConcurrency,
                        target: video,
                    },
                    decoder: {
                        readers: [
                            "code_128_reader",
                            "ean_reader",
                            "ean_8_reader",
                            "code_39_reader",
                            "upc_reader",
                            "upc_e_reader",
                        ],
                    },
                },
                (err) => {
                    if (err) {
                        return;
                    }
                    Quagga.start();
                }
            );
            Quagga.onDetected((result) => {
                const barcode = result.codeResult.code;
                Quagga.offDetected();
                Quagga.stop();
                this.ReadBarcode(barcode);
            });
        } catch (err) {
            this.sound.Danger.play().catch(() => {});
            this.videoPreviewRef()?.remove();
            // Surface the camera error to the user via the alert state
            this.state.alert =
                _t("Failed to detect webcam (Error: ") +
                (err.name || "Unknown") +
                " - " +
                (err.message || "") +
                _t(
                    "). Please ensure that your webcam is connected, not in use by another app, and that your browser has permissions."
                );
        }
    }

    stopStream() {
        if (this.stream) {
            this.stream.getTracks().forEach((track) => track.stop());
            this.stream = null;
        }
    }

    /**
     * Function for passing code to the parent component
     */
    ReadBarcode(code) {
        this.stopStream();
        const video = this.videoPreviewRef();
        if (video) {
            video.srcObject = null;
        }
        this.props.close();
        this.props.ReadBarcode(code);
    }

    /**
     * Function for dismiss dialogue
     */
    async _cancel() {
        return this.execButton(this.props.cancel);
    }

    /**
     * Function for dismiss dialogue
     */
    async OnclickConfirmDialogue() {
        return this.execButton(this.props.confirm);
    }

    /**
     * Function for disabling footer buttons
     */
    setButtonsDisabled(disabled) {
        this.isProcess = disabled;
        const modal = this.modalRef();
        if (!modal) {
            return; // safety belt for stable versions
        }
        for (const button of [...modal.querySelectorAll(".modal-footer button")]) {
            button.disabled = disabled;
        }
    }

    /**
     * Function for dismiss dialogue
     */
    async execButton(callback) {
        if (this.isProcess) {
            return;
        }
        this.setButtonsDisabled(true);
        if (callback) {
            let shouldClose;
            try {
                shouldClose = await callback();
            } catch (e) {
                this.props.close();
                throw e;
            }
            if (shouldClose === false) {
                this.setButtonsDisabled(false);
                return;
            }
        }
        this.props.close();
    }
}
