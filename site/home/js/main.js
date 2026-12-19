/* Lumen landing: motion, scroll choreography, mini-UIs */
(() => {
  gsap.registerPlugin(ScrollTrigger, SplitText);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = matchMedia('(pointer: fine)').matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const GL = () => window.LUMEN && window.LUMEN.S;
  const setS = (k, v) => { const S = GL(); if (S) S[k] = v; };

  /* ---------- Smooth scroll ---------- */
  /**
   * Initializes Lenis inertial scrolling engine synchronized with GSAP ScrollTrigger ticker.
   * lagSmoothing is disabled to avoid time-dilation jumps during intensive WebGL rendering frames.
   */
  // RequestAnimationFrame coupling: syncs Lenis wheel interpolation directly with GSAP's internal clock
  let lenis = null;
  if (!reduce) {
    lenis = new Lenis({ lerp: 0.085, smoothWheel: true, wheelMultiplier: 0.95 });
    lenis.on('scroll', ScrollTrigger.update);
    gsap.ticker.add((t) => lenis.raf(t * 1000));
    gsap.ticker.lagSmoothing(0);
  }
  /**
   * Smooth anchor jump navigation:
   * Intercepts in-page hash links, applies a 20px offset to compensate for floating header clearance,
   * and drives a 1.6s Lenis smooth scroll easing animation with native fallback.
   */
  $$('a[href^="#"]').forEach((a) => a.addEventListener('click', (e) => {
    const id = a.getAttribute('href');
    if (id.length < 2) return;
    const el = $(id); if (!el) return;
    e.preventDefault();
    lenis ? lenis.scrollTo(el, { offset: id === '#top' ? 0 : -20, duration: 1.6 }) : el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth' });
  }));

  /* ---------- Nav: tint on scroll, hide on fast down-scroll ---------- */
  /**
   * Directional scroll listener for floating navigation header:
   * Applies backdrop blur styling past 40px scroll depth, hides on continuous downward scroll,
   * and immediately restores visibility upon upward user momentum.
   */
  const nav = $('#nav');
  let lastY = 0;
  // Directional delta thresholding (+/- 4px deadband) prevents micro-jitter toggling during momentum deceleration
  const onScroll = () => {
    const y = scrollY;
    nav.classList.toggle('scrolled', y > 40);
    nav.classList.toggle('hide', y > 600 && y > lastY + 4);
    if (y < lastY - 4) nav.classList.remove('hide');
    lastY = y;
  };
  addEventListener('scroll', onScroll, { passive: true });

  /* ---------- Phone menu drawer ---------- */
  // Same open/close contract as the Board/Docs Lumen header: Escape closes,
  // the page behind the drawer does not scroll, and choosing a link closes it.
  const menuBtn = $('#menuBtn'), navDrawer = $('#navDrawer');
  if (menuBtn && navDrawer) {
    const phone = matchMedia('(max-width: 860px)');
    const setMenu = (open) => {
      menuBtn.setAttribute('aria-expanded', String(open));
      menuBtn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
      $('.menu-label', menuBtn).textContent = open ? 'Close' : 'Menu';
      navDrawer.dataset.open = open ? 'true' : 'false';
      document.body.style.overflow = open ? 'hidden' : '';
      if (lenis) open ? lenis.stop() : lenis.start();
    };
    menuBtn.addEventListener('click', () => setMenu(menuBtn.getAttribute('aria-expanded') !== 'true'));
    $$('a', navDrawer).forEach((a) => a.addEventListener('click', () => setMenu(false)));
    addEventListener('keydown', (e) => { if (e.key === 'Escape' && navDrawer.dataset.open === 'true') setMenu(false); });
    const closeAbovePhone = () => { if (!phone.matches) setMenu(false); };
    phone.addEventListener ? phone.addEventListener('change', closeAbovePhone) : phone.addListener(closeAbovePhone);
  }

  /* ---------- Render the WebGL scene only when a 3D section is on screen ---------- */
  /**
   * Energy-efficient WebGL visibility governor:
   * Monitors all sections marked with [data-gl]; when none intersect the expanded viewport margin,
   * the 60fps render loop pauses to eliminate GPU battery drain.
   */
  const glSections = new Set();
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => en.isIntersecting ? glSections.add(en.target) : glSections.delete(en.target));
    window.LUMEN && window.LUMEN.setActive(glSections.size > 0);
  }, { rootMargin: '10% 0px' });
  $$('[data-gl]').forEach((s) => io.observe(s));

  /* ---------- Mini UI: autoscale bars ---------- */
  // Dynamically generates 22 animated workload bars with staggered CSS keyframe delay intervals
  // Sinusoidal height variation with positive linear drift models fluctuating server cluster load
  const bars = $('#bars');
  // Brier loss series injected from build/scores.json by build-home.mjs.
  const SNAP = window.TAOTELL_SNAPSHOT || {
    counts: { questions: 0, settled: 0 },
    brier: [],
    cumulative: [],
  };
  const brier = SNAP.brier.length ? SNAP.brier : [0];
  const barHeights = brier.map((v) => Math.round(22 + (v / 0.85) * 74));
  barHeights.forEach((h, i) => {
    const b = document.createElement('i');
    b.style.setProperty('--h', h + '%');
    b.style.setProperty('--d', (i * 0.08).toFixed(2) + 's');
    if (i > 19) b.className = 'hot';
    bars.appendChild(b);
  });

  /* ---------- Mini UI: typed deploy ---------- */
  /**
   * Simulates asynchronous CLI interactive model deployment typing:
   * Types visible terminal characters with realistic randomized delay intervals while
   * correctly skipping and auto-closing nested HTML syntax-highlighting tags via colorize().
   */
  const codeEl = $('#codeType');
  const codeLines = [
    '<span class="c"># GET-only JSON, no key, no account</span>',
    '<span class="k">$</span> curl -s taotell/health',
    `<span class="g">✓</span> {"questions": ${SNAP.counts.questions}, "settled": ${SNAP.counts.settled}}`,
    '<span class="k">$</span> curl -s taotell/questions',
    '<span class="k">→</span> /questions /records /calibration',
  ];
  const typeCode = async () => {
    while (true) {
      codeEl.innerHTML = '';
      for (const line of codeLines) {
        const row = document.createElement('div');
        codeEl.appendChild(row);
        if (line.startsWith('<span class="g">') || line.startsWith('<span class="k">→')) {
          await new Promise((r) => setTimeout(r, 520));
          row.innerHTML = line;
          continue;
        }
        // type visible characters while preserving markup
        const tmp = document.createElement('div'); tmp.innerHTML = line;
        const text = tmp.textContent;
        for (let i = 0; i <= text.length; i++) {
          row.innerHTML = colorize(line, i) + '<span class="caret"></span>';
          await new Promise((r) => setTimeout(r, 26 + Math.random() * 30));
        }
        row.innerHTML = line;
      }
      codeEl.lastChild.innerHTML += ' <span class="caret"></span>';
      await new Promise((r) => setTimeout(r, 4200));
    }
  };
  // returns `line` markup truncated to n visible characters
  // HTML-aware substring slicer: preserves unopened or unclosed inline span elements during incremental typing
  function colorize(html, n) {
    let out = '', count = 0, i = 0;
    while (i < html.length && count < n) {
      if (html[i] === '<') { const j = html.indexOf('>', i); out += html.slice(i, j + 1); i = j + 1; continue; }
      if (html[i] === '&') { const j = html.indexOf(';', i); out += html.slice(i, j + 1); i = j + 1; count++; continue; }
      out += html[i]; i++; count++;
    }
    const opens = (out.match(/<span/g) || []).length, closes = (out.match(/<\/span>/g) || []).length;
    return out + '</span>'.repeat(Math.max(0, opens - closes));
  }
  if (reduce) codeEl.innerHTML = codeLines.map((l) => `<div>${l}</div>`).join('');
  else new IntersectionObserver((e, o) => { if (e[0].isIntersecting) { typeCode(); o.disconnect(); } }).observe(codeEl);

  /* ---------- Console chart: real cumulative mean Brier ---------- */
  /**
   * Template area/line chart adapted to real data:
   * four cumulative mean Brier points from build/scores.json, one per settled
   * question. Same grid, gradient fill, glow and non-scaling stroke as the
   * template chart; a dotted 0.25 baseline marks the reference level.
   */
  (() => {
    const svg = $('#trafficChart');
    if (!svg) return;
    const W = 800, H = 170;
    // Cumulative mean Brier injected from build/scores.json by build-home.mjs.
    const series = SNAP.cumulative.length ? SNAP.cumulative : [0];
    const N = series.length;
    const max = 0.85, min = 0;
    const padX = 18, top = 12, bottom = H;
    const y = (v) => top + (1 - (v - min) / (max - min)) * (H - top);
    const x = (i) => (N === 1 ? W / 2 : padX + (i / (N - 1)) * (W - padX * 2));
    // Template gradient fill and a soft glow on the accent line.
    let html = '<defs>'
      + '<linearGradient id="tc0" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff6a2b" stop-opacity=".55"/><stop offset="1" stop-color="#ff6a2b" stop-opacity=".04"/></linearGradient>'
      + '<filter id="tcGlow" x="-20%" y="-60%" width="140%" height="260%"><feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
      + '</defs>';
    // Template quarter-height grid.
    for (let g = 0; g < 4; g++) {
      const gy = top + (g / 4) * (H - top);
      html += `<line x1="0" x2="${W}" y1="${gy}" y2="${gy}" stroke="rgba(255,255,255,.05)"/>`;
    }
    // Dotted 0.25 reference baseline.
    html += `<line x1="0" x2="${W}" y1="${y(0.25)}" y2="${y(0.25)}" stroke="rgba(255,180,135,.65)" stroke-width="1.2" stroke-dasharray="2 6"/>`;
    // Area fill + glowing line + point markers.
    let line = `M${x(0)},${y(series[0])}`;
    for (let i = 1; i < N; i++) line += ` L${x(i)},${y(series[i])}`;
    html += `<path d="${line} L${x(N - 1)},${bottom} L${x(0)},${bottom} Z" fill="url(#tc0)"/>`;
    html += `<path d="${line}" fill="none" stroke="#ff6a2b" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke" filter="url(#tcGlow)"/>`;
    series.forEach((v, i) => {
      const vx = x(i), vy = y(v);
      html += `<circle cx="${vx}" cy="${vy}" r="3.2" fill="#ffb487" stroke="#07080b" stroke-width="1.5"/>`;
    });
    svg.innerHTML = html;
  })();

  /* ---------- Section rail ---------- */
  // Highlights the section crossing the viewport centre; links reuse the
  // existing Lenis smooth-scroll handler above.
  (() => {
    const rail = $('.section-rail');
    if (!rail) return;
    const links = $$('a', rail);
    const byId = new Map(links.map((a) => [a.getAttribute('href').slice(1), a]));
    const setActive = (id) => links.forEach((a) => {
      const on = byId.get(id) === a;
      a.classList.toggle('act', on);
      if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
    });
    const io = new IntersectionObserver((entries) => {
      entries.forEach((en) => { if (en.isIntersecting) setActive(en.target.id); });
    }, { rootMargin: '-50% 0px -50% 0px' });
    byId.forEach((_, id) => {
      const el = document.getElementById(id);
      if (el) io.observe(el);
    });
  })();

  /* ---------- FAQ ---------- */
  /**
   * Accessible single-open accordion component:
   * Toggles aria-expanded attributes on click and triggers ScrollTrigger.refresh()
   * following CSS height transitions to maintain accurate page scroll markers.
   */
  // Layout reflow callback: triggers GSAP ScrollTrigger marker recalculation once CSS height transition settles
  $$('.qa button').forEach((b) => b.addEventListener('click', () => {
    const qa = b.parentElement, open = !qa.classList.contains('open');
    $$('.qa').forEach((q) => { q.classList.remove('open'); $('button', q).setAttribute('aria-expanded', 'false'); });
    if (open) { qa.classList.add('open'); b.setAttribute('aria-expanded', 'true'); }
    setTimeout(() => ScrollTrigger.refresh(), 600);
  }));

  /* ---------- Cursor spotlight on cells, magnetic buttons ---------- */
  /**
   * Pointer tracking micro-interactions:
   * - Injects relative cursor coordinates (--x, --y) into element styles to render radial glass spotlights.
   * - Implements spring-damped magnetic pull attraction on high-priority interactive buttons.
   */
  /**
   * Radial cursor spotlight tracking:
   * Calculates element-relative pointer coordinates and binds --x, --y CSS custom properties
   * to render interactive ambient specular glows across feature cards.
   */
  $$('.spot').forEach((c) => c.addEventListener('pointermove', (e) => {
    const r = c.getBoundingClientRect();
    c.style.setProperty('--x', e.clientX - r.left + 'px'); c.style.setProperty('--y', e.clientY - r.top + 'px');
  }));
  // Physics-based spring pull: scales translation proportional to pointer displacement from element centroid
  if (fine && !reduce) $$('.magnetic').forEach((el) => {
    el.addEventListener('mousemove', (e) => {
      const r = el.getBoundingClientRect();
      gsap.to(el, { x: (e.clientX - r.left - r.width / 2) * 0.22, y: (e.clientY - r.top - r.height / 2) * 0.3, duration: 0.4, ease: 'power3.out' });
    });
    el.addEventListener('mouseleave', () => gsap.to(el, { x: 0, y: 0, duration: 0.7, ease: 'power3.out' }));
  });

  /* ---------- One-shot "in view" classes (ring, meter, terminal) ---------- */
  const inIO = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('in'); inIO.unobserve(e.target); } }), { threshold: 0.35 });
  $$('.cell').forEach((el) => inIO.observe(el));

  /* ---------- Morph section stage logic (shared by motion + reduced) ---------- */
  /**
   * Coordinates UI transitions synchronized with WebGL morph states:
   * Manages active card stage classes, drives staggered entrance/exit blurs on copy blocks,
   * and scales floating telemetry HUD badges.
   * @param {number} i - Target stage index [0, 1, 2]
   */
  const stages = $$('.stage'), huds = $$('.hud .tag'), railNum = $('#railNum'), railBar = $('#railBar');
  let curStage = -1;
  const showStage = (i) => {
    if (i === curStage) return;
    const prev = curStage; curStage = i;
    railNum.textContent = String(i + 1).padStart(2, '0');
    stages.forEach((s, k) => {
      if (k === i) {
        s.classList.add('on');
        if (!reduce) gsap.fromTo(s.children, { y: 34, opacity: 0, filter: 'blur(8px)' }, { y: 0, opacity: 1, filter: 'blur(0px)', duration: 0.8, ease: 'expo.out', stagger: 0.06, overwrite: true });
      } else if (k === prev && !reduce) {
        gsap.to(s.children, { y: -24, opacity: 0, filter: 'blur(6px)', duration: 0.35, ease: 'power2.in', stagger: 0.02, overwrite: true, onComplete: () => s.classList.remove('on') });
      } else s.classList.remove('on');
    });
    huds.forEach((h) => {
      const on = +h.dataset.hud === i;
      gsap.to(h, { opacity: on ? 1 : 0, y: on ? 0 : 10, scale: on ? 1 : 0.96, duration: on ? 0.7 : 0.3, delay: on ? 0.35 + Math.random() * 0.3 : 0, ease: 'power3.out', overwrite: true });
    });
  };

  /* =================== MOTION =================== */
  const init = () => {
    if (reduce) {
      $$('[data-hero-fade]').forEach((e) => e.style.opacity = 1);
      $$('[data-count]').forEach((el) => el.textContent = (+el.dataset.count).toLocaleString('en-US', { maximumFractionDigits: +(el.dataset.dec || 0) }));
      showStage(0);
      return;
    }

    /* Hero entrance */
    /**
     * Cinematic hero entrance choreography:
     * Deconstructs display headline into line-masked word spans with rotational rise easing,
     * staggered blur-removal on supporting copy, and initiation of WebGL core spin-up.
     */
    const h1 = $('.hero h1');
    SplitText.create(h1, {
      type: 'words,lines', mask: 'lines', autoSplit: true,
      onSplit(self) {
        return gsap.from(self.words, { yPercent: 115, rotate: 4, opacity: 0, duration: 1.25, ease: 'expo.out', stagger: 0.075, delay: 0.25 });
      },
    });
    gsap.fromTo('[data-hero-fade]', { y: 26, opacity: 0, filter: 'blur(6px)' },
      { y: 0, opacity: 1, filter: 'blur(0px)', duration: 1.1, ease: 'power3.out', stagger: 0.09, delay: 0.55, clearProps: 'filter' });
    gsap.from('.nav', { y: -30, opacity: 0, duration: 1, ease: 'power3.out', delay: 0.2 });
    const startIntro = () => window.LUMEN && window.LUMEN.intro && window.LUMEN.intro();
    window.LUMEN ? startIntro() : addEventListener('lumen:ready', startIntro, { once: true });

    /* Hero content parallax out */
    gsap.to('.hero-copy', { yPercent: -18, opacity: 0.0, ease: 'none', scrollTrigger: { trigger: '.hero', start: 'top top', end: 'bottom 15%', scrub: true } });
    gsap.to('.telemetry', { y: -40, opacity: 0, ease: 'none', scrollTrigger: { trigger: '.hero', start: '55% top', end: 'bottom top', scrub: true } });

    /* 3D choreography: write scroll progress into the scene */
    ScrollTrigger.create({ trigger: '.hero', start: 'top top', endTrigger: '.statement', end: 'bottom 70%', scrub: true, onUpdate: (s) => setS('hero', s.progress) });
    ScrollTrigger.create({ trigger: '.morph', start: 'top bottom', end: 'top top', onUpdate: (s) => setS('morphIn', s.progress) });
    ScrollTrigger.create({ trigger: '.cta', start: 'top bottom', end: 'top 15%', onUpdate: (s) => setS('cta', s.progress) });

    /* Pinned morph: halo -> globe -> fabric with holds between */
    /**
     * Piecewise progression curve for pinned 3D section:
     * Introduces deliberate dwell holds at key stages (0: Halo, 1: Global Grid, 2: Fabric)
     * connected by linear travel interpolation intervals across 3.2 viewports of scroll depth.
     */
    const map = (p) => {
      // hold 0 | travel to 1 | hold 1 | travel to 2 | hold 2
      if (p < 0.14) return 0;
      if (p < 0.42) return (p - 0.14) / 0.28;
      if (p < 0.58) return 1;
      if (p < 0.86) return 1 + (p - 0.58) / 0.28;
      return 2;
    };
    ScrollTrigger.create({
      trigger: '.morph', start: 'top top', end: () => '+=' + innerHeight * 3.2, pin: true, scrub: true,
      onUpdate: (s) => {
        const m = map(s.progress);
        setS('morph', m);
        railBar.style.transform = `scaleX(${s.progress})`;
        showStage(m < 0.5 ? 0 : m < 1.5 ? 1 : 2);
      },
    });
    showStage(0);

    /* Statement: scroll-fill per line */
    /**
     * Reading progress text illumination:
     * Uses SplitText to segment paragraph into distinct lines and scrubs the background-position
     * of a linear gradient mask from dim grey to brilliant white as each line traverses the viewport.
     */
    SplitText.create('.fill-text', {
      type: 'lines', linesClass: 'line', autoSplit: true,
      onSplit(self) {
        return self.lines.map((l) => gsap.to(l, { backgroundPosition: '0% 0', ease: 'none',
          scrollTrigger: { trigger: l, start: 'top 82%', end: 'bottom 42%', scrub: true } }));
      },
    });
    gsap.from('.statement-foot', { opacity: 0, y: 20, duration: 1, ease: 'power3.out', scrollTrigger: { trigger: '.statement-foot', start: 'top 90%' } });

    /* Section headings: line mask rise */
    $$('[data-split]').forEach((el) => SplitText.create(el, {
      type: 'lines', mask: 'lines', autoSplit: true,
      onSplit(self) {
        return gsap.from(self.lines, { yPercent: 105, duration: 1.15, ease: 'expo.out', stagger: 0.1, scrollTrigger: { trigger: el, start: 'top 86%' } });
      },
    }));
    $$('[data-reveal-one]').forEach((el) => gsap.from(el, { y: 24, opacity: 0, duration: 1, ease: 'power3.out', delay: 0.15, scrollTrigger: { trigger: el, start: 'top 88%' } }));
    $$('[data-reveal]').forEach((g) => gsap.fromTo(g.children, { y: 50, opacity: 0 }, { y: 0, opacity: 1, duration: 1, ease: 'power3.out', stagger: 0.08, clearProps: 'transform,opacity', scrollTrigger: { trigger: g, start: 'top 84%' } }));
    gsap.from('.logos', { opacity: 0, y: 20, duration: 1.2, ease: 'power3.out', delay: 1.2 });

    /* Counters */
    /**
     * Numerical counter roll-up animations:
     * Triggers smooth power3.out numerical interpolation when stat cards enter the viewport,
     * applying locale-aware comma grouping and fixed decimal precision.
     */
    $$('[data-count]').forEach((el) => {
      const end = +el.dataset.count, dec = +(el.dataset.dec || 0), o = { v: 0 };
      gsap.to(o, { v: end, duration: 2.2, ease: 'power3.out', scrollTrigger: { trigger: el, start: 'top 88%' },
        onUpdate: () => el.textContent = o.v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }) });
    });

    /* Console: 3D tilt into place */
    /**
     * 3D isometric perspective entrance:
     * Smoothly rotates mock console interface from a 32-degree pitch angle back to orthographic alignment,
     * complemented by staggered reveals on peripheral floating status badges.
     */
    gsap.fromTo('#mock', { rotateX: 32, scale: 0.86, y: 60 }, { rotateX: 0, scale: 1, y: 0, ease: 'none',
      scrollTrigger: { trigger: '.mock-stage', start: 'top 95%', end: 'top 25%', scrub: 0.6 } });
    gsap.from('.float', { opacity: 0, scale: 0.9, duration: 1, ease: 'power3.out', stagger: 0.2, scrollTrigger: { trigger: '.mock-stage', start: 'top 45%' } });

    /* Generic parallax */
    /**
     * Declarative parallax translation engine:
     * Inspects data-speed coefficients across background and foreground decor elements,
     * mapping vertical displacement scrub timelines relative to the parent section boundary.
     */
    $$('[data-speed]').forEach((el) => gsap.to(el, { y: () => -80 * +el.dataset.speed, ease: 'none',
      scrollTrigger: { trigger: el.closest('section'), start: 'top bottom', end: 'bottom top', scrub: true, invalidateOnRefresh: true } }));

    /* Stacking cards */
    /**
     * Sticky card stacking deck effect:
     * Progressively scales down preceding cards (scale: 0.93) and applies brightness falloff (brightness: 0.5)
     * as subsequent cards scroll over them in the sticky stacking container.
     */
    const cards = $$('.stack-card');
    cards.forEach((card, i) => {
      if (i === cards.length - 1) return;
      gsap.fromTo(card, { scale: 1, filter: 'brightness(1)' },
        { scale: 0.93, filter: 'brightness(0.5)', ease: 'none',
          scrollTrigger: { trigger: cards[i + 1], start: 'top bottom', end: 'top 120px', scrub: true } });
    });
    cards.forEach((card) => gsap.from(card.querySelector('.visual'), { clipPath: 'inset(12% 12% 12% 12% round 20px)', opacity: 0.2, duration: 1.3, ease: 'expo.out',
      scrollTrigger: { trigger: card, start: 'top 75%' } }));

    /* CTA headline grows slightly as the core rises */
    gsap.fromTo('.cta h2', { scale: 0.92 }, { scale: 1, ease: 'none', scrollTrigger: { trigger: '.cta', start: 'top bottom', end: 'top 20%', scrub: true } });

    /* Footer wordmark rises */
    /**
     * Massive footer brand wordmark entrance:
     * Scrubs upward parallax translation from 40% vertical offset to flush alignment
     * as the footer landmark scrolls into view.
     */
    gsap.from('.wordmark', { yPercent: 40, opacity: 0, ease: 'none', scrollTrigger: { trigger: '.footer', start: 'top bottom', end: 'bottom bottom', scrub: true } });

    // Global layout recalculation: guarantees pinpoint ScrollTrigger marker accuracy once web fonts and images fully settle
    addEventListener('load', () => ScrollTrigger.refresh());
  };

  document.fonts.ready.then(init);
})();
