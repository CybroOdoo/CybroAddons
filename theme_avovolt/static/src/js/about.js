import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/* =========================================================
   AvoVolt — About page interactions
   Loaded only on the About page. Shared navigation, parallax
   and [data-reveal] animations remain in the theme main.js.
   ========================================================= */
function initAvovoltAbout() {

  const initAboutPage = () => {
    const root = document.querySelector('#wrap.about-page');
    if (!root || root.dataset.aboutInitialized === 'true') return;
    root.dataset.aboutInitialized = 'true';

    const $ = (selector, context = root) => context.querySelector(selector);
    const $$ = (selector, context = root) => Array.from(context.querySelectorAll(selector));
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* Manifesto: progressively illuminate words as the paragraph enters view. */
    const reveal = $('#axReveal');
    if (reveal) {
      const originalText = reveal.textContent.trim().replace(/\s+/g, ' ');
      reveal.setAttribute('aria-label', originalText);
      reveal.textContent = '';

      const fragment = document.createDocumentFragment();
      originalText.split(' ').forEach((word, index) => {
        if (index) fragment.appendChild(document.createTextNode(' '));
        const span = document.createElement('span');
        span.className = 'w';
        span.setAttribute('aria-hidden', 'true');
        span.textContent = word;
        fragment.appendChild(span);
      });
      reveal.appendChild(fragment);

      const words = $$('.w', reveal);
      if (reduceMotion || !('requestAnimationFrame' in window)) {
        words.forEach((word) => word.classList.add('on'));
      } else {
        let ticking = false;
        const updateReveal = () => {
          ticking = false;
          const rect = reveal.getBoundingClientRect();
          const viewportHeight = window.innerHeight;
          const start = viewportHeight * 0.85;
          const end = viewportHeight * 0.45;
          const progress = Math.min(1, Math.max(0,
            (start - rect.top) / (start - end + rect.height)
          ));
          const litCount = Math.round(progress * words.length);
          words.forEach((word, index) => word.classList.toggle('on', index < litCount));
        };
        const requestUpdate = () => {
          if (ticking) return;
          ticking = true;
          window.requestAnimationFrame(updateReveal);
        };
        window.addEventListener('scroll', requestUpdate, { passive: true });
        window.addEventListener('resize', requestUpdate, { passive: true });
        updateReveal();
      }
    }

    /* Timeline: keep the year and progress ticks aligned with the active milestone. */
    const events = $$('#axEvents li');
    const yearElement = $('#axYear');
    const ticks = $$('#axTicks li');

    if (events.length && yearElement) {
      let activeIndex = -1;
      let yearTimer = null;

      const setActive = (event) => {
        const index = events.indexOf(event);
        if (index < 0 || index === activeIndex) return;
        activeIndex = index;

        events.forEach((item, itemIndex) => {
          item.classList.toggle('is-active', itemIndex === index);
        });
        ticks.forEach((tick, tickIndex) => {
          tick.classList.toggle('is-on', tickIndex <= index);
        });

        const nextYear = event.dataset.year || '';
        if (yearElement.textContent === nextYear) return;

        if (reduceMotion) {
          yearElement.textContent = nextYear;
          return;
        }

        yearElement.classList.add('is-out');
        window.clearTimeout(yearTimer);
        yearTimer = window.setTimeout(() => {
          yearElement.textContent = nextYear;
          yearElement.classList.remove('is-out');
        }, 180);
      };

      const desktopTimeline = window.matchMedia('(min-width: 1025px)').matches;

      if (desktopTimeline) {
        const eventsContainer = $('#axEvents');
        let timelineFrame = false;

        const updateTimeline = () => {
          timelineFrame = false;
          if (!eventsContainer) return;

          const maxScroll = Math.max(0, eventsContainer.scrollHeight - eventsContainer.clientHeight);
          const scrollTop = eventsContainer.scrollTop;

          if (scrollTop <= 2) {
            setActive(events[0]);
            return;
          }
          if (scrollTop >= maxScroll - 2) {
            setActive(events[events.length - 1]);
            return;
          }

          const readingLine = scrollTop + eventsContainer.clientHeight * 0.38;
          let closestEvent = events[0];
          let closestDistance = Infinity;

          events.forEach((event) => {
            const eventCenter = event.offsetTop + event.offsetHeight * 0.35;
            const distance = Math.abs(eventCenter - readingLine);
            if (distance < closestDistance) {
              closestDistance = distance;
              closestEvent = event;
            }
          });
          setActive(closestEvent);
        };

        const requestTimelineUpdate = () => {
          if (timelineFrame) return;
          timelineFrame = true;
          window.requestAnimationFrame(updateTimeline);
        };

        eventsContainer.scrollTop = 0;
        setActive(events[0]);
        eventsContainer.addEventListener('scroll', requestTimelineUpdate, { passive: true });
        window.addEventListener('resize', requestTimelineUpdate, { passive: true });
        requestTimelineUpdate();
      } else {
        events.forEach((event) => event.classList.add('is-active'));
        ticks.forEach((tick) => tick.classList.add('is-on'));
        setActive(events[0]);
      }
    }

    /* Optional office clocks: works when .ax-time elements are added to the page. */
    const clocks = $$('.ax-time');
    const updateClocks = () => {
      const now = new Date();
      clocks.forEach((clock) => {
        const timezone = clock.dataset.tz;
        if (!timezone) return;
        try {
          const time = now.toLocaleTimeString('en-GB', {
            hour: '2-digit', minute: '2-digit', timeZone: timezone,
          });
          const zone = new Intl.DateTimeFormat('en-US', {
            timeZone: timezone,
            timeZoneName: 'short',
          }).formatToParts(now).find((part) => part.type === 'timeZoneName');
          clock.textContent = zone ? `${time} · ${zone.value}` : time;
        } catch (error) {
          clock.textContent = '';
        }
      });
    };

    if (clocks.length) {
      updateClocks();
      window.setInterval(updateClocks, 30000);
    }
  };

  initAboutPage();
}

class AvovoltAboutInteraction extends Interaction {
  static selector = "#wrap.about-page";

  start() {
    initAvovoltAbout();
  }
}

registry.category("public.interactions").add(
  "theme_avovolt.about",
  AvovoltAboutInteraction
);
