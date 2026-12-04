import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import { rpc } from "@web/core/network/rpc";

/* AvoVolt Membership — Odoo website page */
function initAvovoltMembership() {

  const page = document.querySelector('.membership-page');
  if (!page || page.dataset.membershipReady === '1') return;
  page.dataset.membershipReady = '1';

  const $ = (selector, context = page) => context.querySelector(selector);
  const $$ = (selector, context = page) => Array.from(context.querySelectorAll(selector));
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fmtINR = (value) => '₹' + Math.round(value).toLocaleString('en-IN');

  const PLANS = {
    essential: { name: 'Essential', fee: { m: 0, y: 0 }, rate: 24, bookingFee: 49 },
    avolt: { name: 'Avolt', fee: { m: 499, y: 4990 }, rate: 18, bookingFee: 0 },
    prime: { name: 'Avolt Prime', fee: { m: 1299, y: 12990 }, rate: 14, bookingFee: 0 },
  };
  const KM_PER_KWH = 6.5;
  let billing = 'm';

  const monthlyFee = (plan, bill = billing) => bill === 'y' ? plan.fee.y / 12 : plan.fee.m;

  /* Billing toggle */
  const toggle = $('#mbBilling');
  if (!toggle) return;
  const thumb = $('.mb-billing-thumb', toggle);

  const placeThumb = () => {
    const active = $('[aria-checked="true"]', toggle);
    if (!active || !thumb) return;
    thumb.style.width = `${active.offsetWidth}px`;
    thumb.style.transform = `translateX(${active.offsetLeft - 4}px)`;
  };

  /* Calculator */
  const range = $('#calcRange');
  const bars = $('#calcBars');
  const verdict = $('#calcVerdict');
  const kwhOutput = $('#calcKwh');
  const kmOutput = $('#calcKm');

  const renderCalc = () => {
    if (!range || !bars || !verdict) return;
    const kwh = Number(range.value);
    const min = Number(range.min);
    const maxValue = Number(range.max);
    range.style.setProperty('--p', `${((kwh - min) / (maxValue - min)) * 100}%`);
    if (kwhOutput) kwhOutput.textContent = kwh;
    if (kmOutput) kmOutput.textContent = (Math.round(kwh * KM_PER_KWH / 10) * 10).toLocaleString('en-IN');

    const costs = Object.entries(PLANS).map(([key, plan]) => {
      const fee = monthlyFee(plan);
      return { key, plan, fee, energy: kwh * plan.rate, total: fee + kwh * plan.rate };
    });
    const maxCost = Math.max(...costs.map((item) => item.total));
    const best = costs.reduce((a, b) => b.total < a.total ? b : a);

    costs.forEach((item) => {
      const li = $(`[data-plan="${item.key}"]`, bars);
      if (!li) return;
      li.classList.toggle('is-best', item.key === best.key);
      $('.mb-bar-cost', li).textContent = fmtINR(item.total);
      $('.mb-bar-fill', li).style.width = `${maxCost ? (item.total / maxCost) * 100 : 0}%`;
      $('.mb-bar-break', li).textContent = item.fee
        ? `${fmtINR(item.fee)} fee + ${fmtINR(item.energy)} charging`
        : `No fee · ${fmtINR(item.energy)} charging`;
    });

    const base = costs.find((item) => item.key === 'essential');
    if (best.key === 'essential') {
      const avoltFee = monthlyFee(PLANS.avolt);
      const breakeven = Math.ceil(avoltFee / (PLANS.essential.rate - PLANS.avolt.rate));
      verdict.textContent = '';
      verdict.append('At ');
      const strongKwh = document.createElement('b');
      strongKwh.textContent = `${kwh} kWh`;
      verdict.append(strongKwh, ' a month, Essential is your best value. Avolt starts saving you money above ');
      const strongBreak = document.createElement('b');
      strongBreak.textContent = `${breakeven} kWh`;
      verdict.append(strongBreak, ' a month.');
    } else {
      const saving = base.total - best.total;
      verdict.textContent = '';
      verdict.append(`At ${kwh} kWh a month, ${best.plan.name} saves you `);
      const monthly = document.createElement('b');
      monthly.className = 'accent';
      monthly.textContent = fmtINR(saving);
      verdict.append(monthly, ' a month, or ');
      const yearly = document.createElement('b');
      yearly.className = 'accent';
      yearly.textContent = fmtINR(saving * 12);
      verdict.append(yearly, ' a year, compared with paying as you go.');
    }
  };

  bars.innerHTML = Object.entries(PLANS).map(([key, plan]) => `
    <li class="mb-bar" data-plan="${key}">
      <div class="mb-bar-top">
        <span class="mb-bar-name">${plan.name}<em class="mono-xs">Best value</em></span>
        <b class="mb-bar-cost">₹0</b>
      </div>
      <div class="mb-bar-track"><span class="mb-bar-fill"></span></div>
      <span class="mb-bar-break mono-xs"></span>
    </li>`).join('');

  const setBilling = (bill) => {
    if (!['m', 'y'].includes(bill)) return;
    billing = bill;
    $$('[data-bill]', toggle).forEach((button) => {
      button.setAttribute('aria-checked', String(button.dataset.bill === bill));
    });
    placeThumb();

    $$('.plan-price .amt, .plan-price .per').forEach((node) => {
      node.classList.add('is-swap');
      window.setTimeout(() => {
        node.textContent = node.dataset[bill] || '';
        node.classList.remove('is-swap');
      }, reduceMotion ? 0 : 160);
    });
    $$('.mb-yr').forEach((node) => {
      node.textContent = bill === 'y' ? node.dataset.y : '';
    });
    renderCalc();
  };

  toggle.addEventListener('click', (event) => {
    const button = event.target.closest('[data-bill]');
    if (button) setBilling(button.dataset.bill);
  });
  toggle.addEventListener('keydown', (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    const next = billing === 'm' ? 'y' : 'm';
    setBilling(next);
    $(`[data-bill="${next}"]`, toggle).focus();
  });
  window.addEventListener('resize', placeThumb);
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(placeThumb).catch(() => {});
  }
  placeThumb();
  window.requestAnimationFrame(placeThumb);
  range?.addEventListener('input', renderCalc);
  renderCalc();

  /* FAQ accordion: one item open at a time */
  $$('.mb-q-btn').forEach((button) => {
    button.addEventListener('click', () => {
      const shouldOpen = button.getAttribute('aria-expanded') !== 'true';
      $$('.mb-q-btn').forEach((other) => {
        other.setAttribute('aria-expanded', 'false');
        other.closest('.mb-q')?.classList.remove('is-open');
      });
      button.setAttribute('aria-expanded', String(shouldOpen));
      button.closest('.mb-q')?.classList.toggle('is-open', shouldOpen);
    });
  });

  /* Join drawer — front-end demo only; connect to a server endpoint before production. */
  const root = document.createElement('div');
  root.className = 'bk';
  root.id = 'membershipJoin';
  root.setAttribute('aria-hidden', 'true');
  root.innerHTML = `
    <div class="bk-scrim" data-jn-close></div>
    <aside class="bk-panel" role="dialog" aria-modal="true" aria-labelledby="jnTitle">
      <header class="bk-head">
        <div><p class="mono-xs bk-kicker"><span class="state-dot" aria-hidden="true"></span>Membership</p><h2 class="bk-title" id="jnTitle">Join AvoVolt</h2></div>
        <button class="bk-close" type="button" data-jn-close aria-label="Close"><iconify-icon icon="lucide:x" aria-hidden="true"></iconify-icon></button>
      </header>
      <form class="bk-body" id="jnForm" novalidate>
        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs">01</span>Plan</h3>
          <div class="bk-conns jn-plans" role="radiogroup" aria-label="Plan">
            ${Object.entries(PLANS).map(([key, plan]) => `
              <label class="bk-conn"><input type="radio" name="jnPlan" value="${key}"/>
                <span><b>${plan.name}</b><small>₹${plan.rate} / kWh</small><em class="jn-price" data-plan="${key}"></em></span>
              </label>`).join('')}
          </div>
        </section>
        <section class="bk-sec" id="jnBillSec">
          <h3 class="bk-h"><span class="mono-xs">02</span>Billing</h3>
          <div class="bk-seg" role="radiogroup" aria-label="Billing">
            <label class="bk-seg-opt"><input type="radio" name="jnBill" value="m"/><span>Monthly</span></label>
            <label class="bk-seg-opt"><input type="radio" name="jnBill" value="y"/><span>Yearly · 2 months free</span></label>
          </div>
        </section>
        <section class="bk-sec">
          <h3 class="bk-h"><span class="mono-xs" id="jnDetailsNum">03</span>Your details</h3>
          <div class="bk-fields">
            <label class="bk-field"><span class="mono-xs">Full name</span><input type="text" id="jnName" autocomplete="name" placeholder="Aarav Sharma"/><em class="bk-error" hidden>Enter your name.</em></label>
            <label class="bk-field"><span class="mono-xs">Mobile</span><span class="bk-phone"><i>+91</i><input type="tel" id="jnPhone" autocomplete="tel-national" inputmode="numeric" maxlength="10" placeholder="98765 43210"/></span><em class="bk-error" hidden>Enter a valid 10-digit mobile number.</em></label>
            <label class="bk-field bk-field-wide"><span class="mono-xs">Email</span><input type="email" id="jnEmail" autocomplete="email" placeholder="you@example.com"/><em class="bk-error" hidden>Enter a valid email address.</em></label>
            <label class="bk-field bk-field-wide"><span class="mono-xs">Vehicle <small>(optional)</small></span><input type="text" id="jnVehicle" placeholder="e.g. BMW i5, Tata Nexon EV"/></label>
          </div>
          <p class="jn-terms">Submitting sends a membership request to our team. It does not activate a membership or collect payment.</p>
        </section>
        <p class="bk-error" id="jnSubmitError" role="alert" hidden></p>
      </form>
      <footer class="bk-foot" id="jnFoot">
        <div class="bk-sum"><span class="bk-sum-when" id="jnSumPlan"></span><span class="bk-sum-cost"><b id="jnSumCost"></b><small id="jnSumNote"></small></span></div>
        <button class="btn btn-primary bk-submit" type="submit" form="jnForm" id="jnSubmit">Send membership request</button>
      </footer>
      <div class="bk-done" id="jnDone" hidden tabindex="-1"></div>
    </aside>`;
  document.body.appendChild(root);

  const panel = $('.bk-panel', root);
  const form = $('#jnForm', root);
  const fields = {
    name: $('#jnName', root), phone: $('#jnPhone', root),
    email: $('#jnEmail', root), vehicle: $('#jnVehicle', root),
  };
  const join = { plan: 'avolt', bill: 'm' };
  let lastTrigger = null;

  const renderJoin = () => {
    const plan = PLANS[join.plan];
    const free = plan.fee.m === 0;
    $$('input[name="jnPlan"]', root).forEach((input) => { input.checked = input.value === join.plan; });
    $$('input[name="jnBill"]', root).forEach((input) => { input.checked = input.value === join.bill; });
    $$('.jn-price', root).forEach((node) => {
      const selectedPlan = PLANS[node.dataset.plan];
      node.textContent = selectedPlan.fee.m === 0 ? 'Free'
        : join.bill === 'y' ? `${fmtINR(selectedPlan.fee.y)} / year`
        : `${fmtINR(selectedPlan.fee.m)} / month`;
      node.classList.toggle('accent', selectedPlan.fee.m !== 0);
    });
    $('#jnBillSec', root).hidden = free;
    $('#jnDetailsNum', root).textContent = free ? '02' : '03';

    const renewal = new Date();
    join.bill === 'y' ? renewal.setFullYear(renewal.getFullYear() + 1) : renewal.setMonth(renewal.getMonth() + 1);
    $('#jnSumPlan', root).textContent = free ? `${plan.name} · pay as you go` : `${plan.name} · ${join.bill === 'y' ? 'Yearly' : 'Monthly'}`;
    $('#jnSumCost', root).textContent = free ? 'Free' : join.bill === 'y' ? `${fmtINR(plan.fee.y)} / year` : `${fmtINR(plan.fee.m)} / month`;
    $('#jnSumNote', root).textContent = free ? `₹${plan.rate}/kWh · no commitment`
      : `Renews ${renewal.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })} · cancel anytime`;
    $('#jnSubmit', root).textContent = 'Send membership request';
  };

  root.addEventListener('change', (event) => {
    if (event.target.name === 'jnPlan') { join.plan = event.target.value; renderJoin(); }
    if (event.target.name === 'jnBill') { join.bill = event.target.value; renderJoin(); }
  });

  fields.phone.addEventListener('input', () => {
    fields.phone.value = fields.phone.value.replace(/\D/g, '').slice(0, 10);
  });
  Object.values(fields).forEach((input) => input.addEventListener('input', () => {
    const field = input.closest('.bk-field');
    field?.classList.remove('has-error');
    const error = $('.bk-error', field);
    if (error) error.hidden = true;
  }));

  const setFieldError = (input, invalid) => {
    const field = input.closest('.bk-field');
    field.classList.toggle('has-error', invalid);
    const error = $('.bk-error', field);
    if (error) error.hidden = !invalid;
    return invalid;
  };

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const invalidFields = [
      setFieldError(fields.name, fields.name.value.trim().length < 2) && fields.name,
      setFieldError(fields.phone, !/^[6-9]\d{9}$/.test(fields.phone.value)) && fields.phone,
      setFieldError(fields.email, !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(fields.email.value.trim())) && fields.email,
    ].filter(Boolean);

    if (invalidFields.length) {
      invalidFields[0].scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' });
      invalidFields[0].focus({ preventScroll: true });
      return;
    }
    const submit = $('#jnSubmit', root);
    const error = $('#jnSubmitError', root);
    submit.disabled = true;
    error.hidden = true;
    try {
      const result = await rpc('/avovolt/lead', { values: {
        kind: 'membership', name: fields.name.value.trim(), phone: fields.phone.value.trim(),
        email: fields.email.value.trim(), vehicle: fields.vehicle.value.trim(), plan: join.plan,
        billing: join.bill === 'y' ? 'Yearly' : 'Monthly',
      } });
      if (!result?.success) throw new Error(result?.error || 'Could not save your request. Please try again.');
      showDemoNotice();
    } catch (requestError) {
      error.textContent = requestError.message || 'Could not save your request. Please try again.';
      error.hidden = false;
    } finally {
      submit.disabled = false;
    }
  });

  const showDemoNotice = () => {
    const done = $('#jnDone', root);
    done.replaceChildren();
    const inner = document.createElement('div');
    inner.className = 'bk-done-inner';
    const heading = document.createElement('h3');
    heading.className = 'bk-done-title';
    heading.textContent = 'Request received';
    const message = document.createElement('p');
    message.className = 'bk-done-sub';
    message.textContent = 'Your membership request has been sent to our team. No membership has been activated and no payment has been collected.';
    const plan = document.createElement('p');
    plan.className = 'bk-done-sub';
    plan.textContent = `${PLANS[join.plan].name} · ${join.bill === 'y' ? 'Yearly' : 'Monthly'} · ${fields.email.value.trim()}`;
    inner.append(heading, message, plan);
    done.append(inner);
    form.hidden = true;
    $('#jnFoot', root).hidden = true;
    done.hidden = false;
    done.focus();
  };

  const openJoin = (planKey, trigger) => {
    lastTrigger = trigger || document.activeElement;
    join.plan = PLANS[planKey] ? planKey : 'avolt';
    join.bill = billing;
    form.hidden = false;
    $('#jnSubmitError', root).hidden = true;
    $('#jnFoot', root).hidden = false;
    const done = $('#jnDone', root);
    done.hidden = true;
    done.replaceChildren();
    form.reset();
    $$('.bk-field', root).forEach((field) => field.classList.remove('has-error'));
    $$('.bk-error', root).forEach((error) => { error.hidden = true; });
    renderJoin();
    form.scrollTop = 0;
    root.setAttribute('aria-hidden', 'false');
    root.classList.add('is-open');
    document.body.classList.add('bk-lock');
    window.setTimeout(() => fields.name.focus({ preventScroll: true }), reduceMotion ? 0 : 350);
  };

  const closeJoin = (restoreFocus = true) => {
    if (!root.classList.contains('is-open')) return;
    root.classList.remove('is-open');
    root.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('bk-lock');
    if (restoreFocus && lastTrigger?.focus) lastTrigger.focus({ preventScroll: true });
  };

  document.addEventListener('click', (event) => {
    const trigger = event.target.closest('[data-join]');
    if (trigger && page.contains(trigger)) {
      event.preventDefault();
      openJoin(trigger.dataset.join, trigger);
      return;
    }
    if (event.target.closest('[data-jn-close]')) closeJoin();
    if (event.target.closest('#membershipJoin [data-book]')) closeJoin(false);
  }, true);

  document.addEventListener('keydown', (event) => {
    if (!root.classList.contains('is-open')) return;
    if (event.key === 'Escape') {
      event.stopPropagation();
      closeJoin();
      return;
    }
    if (event.key === 'Tab') {
      const focusable = $$('button, [href], input:not([disabled])', panel)
        .filter((node) => !node.hidden && node.offsetParent !== null);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus();
      }
    }
  }, true);

  const queryPlan = new URLSearchParams(window.location.search).get('join');
  if (queryPlan) openJoin(queryPlan.toLowerCase());
}

class AvovoltMembershipInteraction extends Interaction {
  static selector = ".membership-page";

  start() {
    initAvovoltMembership();
  }
}

registry.category("public.interactions").add(
  "theme_avovolt.membership",
  AvovoltMembershipInteraction
);
