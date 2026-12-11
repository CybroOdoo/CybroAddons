import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import { rpc } from "@web/core/network/rpc";

export class CtsThemeNewArrivalProduct extends Interaction {

   static selector = ".cts-new-arrivals";

   async willStart() {
       this.el.querySelector('.alert-info').style.display = 'none';
       this.products = await this.waitFor(rpc("/cts_theme_perfume/new_arrivals"));
   }
   start() {
       this.renderAt("cts_theme_perfume.CtsThemeNewArrivalProduct", {
           products: this.products,
       }, this.el.querySelector('.new_arrival_dynamic_section'));
   }

   destroy() {
      this.el.querySelector('.alert-info').style.display = 'block'
   }
}

registry.category("public.interactions").add("cts_theme_perfume.CtsThemeNewArrivalProduct", CtsThemeNewArrivalProduct);