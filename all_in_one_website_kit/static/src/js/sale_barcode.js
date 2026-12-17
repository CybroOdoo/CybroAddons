/** @odoo-module **/

import { Interaction } from '@web/public/interaction';
import { registry } from '@web/core/registry';

import { rpc } from "@web/core/network/rpc";

export class WebsiteSaleBarcode extends Interaction {
        static selector = '.oe_website_sale';
        dynamicContent = {
            '.o_wsale_apply_barcode':{
                 "t-on-click": this.load_quagga.bind(this),
            },
            '.close-website-barcode-modal':{
                "t-on-click": this._onClickCloseModal.bind(this),
            }
    };

    _onClickCloseModal(){
        // Get the stream tracks
        var tracks = this.el.querySelector('video').srcObject.getTracks()
        this.el.querySelector('#mapModal').style.display = 'none'
        // Stop track
        tracks.forEach(function (track) {
            track.stop();
        });
    }

    load_quagga(ev) {
        if (document.querySelectorAll('#barcode_id').length > 0 && navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function') {
            Quagga.init({
                inputStream: {
                    name: "Live",
                    type: "LiveStream",
                    constraints: {
                        video: {
                            facingMode: {
                                exact: "environment"
                            }
                        }
                    },
                    numOfWorkers: navigator.hardwareConcurrency,
                    target: this.el.querySelector('#barcode_id')
                },
                decoder: {
                    readers: ['code_128_reader']
                }
            }, function (err) {
                if (err) {
                    return
                }
                Quagga.start();
            });
            var last_result = [];
            /**
            while detecting the barcode searching for corresponding product
            */
            Quagga.onDetected(function (result) {
                var last_code = result.codeResult.code;
                last_result.push(last_code);
                last_result = [];
                Quagga.stop();
                // Get the stream tracks
                var video = document.querySelector('#barcode_id video');
                if (video && video.srcObject) {
                    var tracks = video.srcObject.getTracks();
                    tracks.forEach(function (track) {
                        track.stop();
                    });
                }

                rpc('/shop/barcodeproduct', {
                    'last_code': result.codeResult.code
                }).then(function (data) {
                    if (data) {
                        if (data.type === 'ir.actions.act_url') {
                            window.location.href = data.url;
                        } else if (data === false) {
                            alert('No Product is available for this barcode.');
                        }
                    } else {
                        alert('No Product is available for this barcode.');
                    }
                });
            });
        }
    }
}

registry.category('public.interactions').add('all_in_one_website_kit.sale_barcode', WebsiteSaleBarcode);
