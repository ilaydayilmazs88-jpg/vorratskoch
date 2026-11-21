(() => {
  'use strict';

  const slides = [...document.querySelectorAll('.slide')];
  const overview = document.getElementById('overview');
  const toggle = document.getElementById('overview-toggle');
  const previous = document.getElementById('prev');
  const next = document.getElementById('next');
  const position = document.getElementById('position');
  const fullscreen = document.getElementById('fullscreen');
  const page = document.documentElement;
  let current = 0;

  const links = slides.map((slide, index) => {
    const link = document.createElement('a');
    const number = document.createElement('span');
    number.textContent = String(index + 1).padStart(2, '0');
    number.setAttribute('aria-hidden', 'true');
    link.href = `#${slide.id}`;
    link.append(number, slide.dataset.label);
    return link;
  });
  overview.append(...links);

  function setOverview(open) {
    overview.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
  }

  function render(index) {
    current = index;
    slides.forEach((slide, slideIndex) => {
      slide.hidden = slideIndex !== current;
      if (slideIndex === current) links[slideIndex].setAttribute('aria-current', 'page');
      else links[slideIndex].removeAttribute('aria-current');
    });
    position.textContent = `${current + 1} / ${slides.length}`;
    previous.disabled = current === 0;
    next.disabled = current === slides.length - 1;
  }

  function show(index, { focusHeading = false } = {}) {
    if (index < 0 || index >= slides.length) return;
    const slide = slides[index];
    const hash = `#${slide.id}`;
    setOverview(false);
    render(index);
    if (location.hash !== hash) history.pushState(null, '', hash);
    if (focusHeading) {
      const heading = document.getElementById(slide.getAttribute('aria-labelledby'));
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
    window.scrollTo(0, 0);
  }

  function renderHash() {
    const index = slides.findIndex(slide => `#${slide.id}` === location.hash);
    render(Math.max(0, index));
  }

  toggle.addEventListener('click', () => {
    const open = overview.hidden;
    setOverview(open);
    if (open) links[current].focus();
  });
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="#"]');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const index = slides.findIndex(slide => link.hash === `#${slide.id}`);
    if (index === -1) return;
    event.preventDefault();
    show(index, { focusHeading: true });
  });
  previous.addEventListener('click', () => show(current - 1));
  next.addEventListener('click', () => show(current + 1));
  window.addEventListener('popstate', renderHash);
  window.addEventListener('hashchange', renderHash);

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !overview.hidden) {
      setOverview(false);
      toggle.focus();
      return;
    }
    if (!overview.hidden || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;

    const destinations = {
      ArrowLeft: current - 1,
      ArrowRight: current + 1,
      Home: 0,
      End: slides.length - 1,
    };
    if (!Object.hasOwn(destinations, event.key)) return;
    event.preventDefault();
    show(destinations[event.key]);
  });

  if (document.fullscreenEnabled && typeof page.requestFullscreen === 'function') {
    fullscreen.hidden = false;
    fullscreen.addEventListener('click', async () => {
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else await page.requestFullscreen();
      } catch {
        fullscreen.hidden = true;
      }
    });
    document.addEventListener('fullscreenchange', () => {
      fullscreen.textContent = document.fullscreenElement ? 'Vollbild beenden' : 'Vollbild';
    });
  }

  page.classList.add('interactive');
  toggle.hidden = false;
  document.getElementById('controls').hidden = false;
  renderHash();
})();
