/* FaceAttend PRO — scroll reveals, count-up, 3D tilt, parallax, scroll storytelling.
   Only transform/opacity are animated, listeners are passive and scroll work is
   batched with requestAnimationFrame, so it stays smooth on ordinary laptops. */
(function () {
  'use strict';
  var doc = document, root = doc.documentElement, body = doc.body;
  if (!body) return;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = window.matchMedia && window.matchMedia('(pointer:fine)').matches;
  var $ = function (s, c) { return (c || doc).querySelector(s); };
  var $$ = function (s, c) { return Array.prototype.slice.call((c || doc).querySelectorAll(s)); };
  root.classList.add('fa-js');

  /* ---------- scroll progress + header shadow + hero parallax (one rAF loop) ---------- */
  var bar = $('.fa-progress') || (function () { var d = doc.createElement('div'); d.className = 'fa-progress'; body.appendChild(d); return d; })();
  var heroBg = $('.workspace-hero');
  var ticking = false;
  function onScroll() {
    if (ticking) return; ticking = true;
    requestAnimationFrame(function () {
      var y = window.pageYOffset || root.scrollTop, h = root.scrollHeight - window.innerHeight;
      bar.style.transform = 'scaleX(' + (h > 0 ? Math.min(1, y / h) : 0) + ')';
      body.classList.toggle('is-scrolled', y > 6);
      if (heroBg && !reduce) heroBg.style.setProperty('--par', Math.min(30, y * .12) + 'px');
      words(); ticking = false;
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll, { passive: true });

  /* ---------- scroll reveal ---------- */
  var appSel = '.main .card, .main .stat-card, .main .table-wrap, .main .person-card, .main .perf-box, .main .warnbox, .main .notice, .main .flow-track, .main .approval-row, .main .msg, .main .work-stat';
  function tagAppItems() {
    $$('.main').forEach(function (m) {
      var n = 0;
      $$(appSel, m).forEach(function (el) {
        if (el.closest('.fa-rv')) return;
        var p = el.parentElement, idx = Array.prototype.indexOf.call(p.children, el);
        el.style.setProperty('--i', Math.min(idx, 8)); el.classList.add('fa-rv'); n++;
      });
    });
  }
  var io = ('IntersectionObserver' in window) ? new IntersectionObserver(function (es) {
    es.forEach(function (e) { if (e.isIntersecting) { var t = e.target; t.classList.add('in'); io.unobserve(t); countIn(t); release(t); } });
  }, { threshold: .12, rootMargin: '0px 0px -6% 0px' }) : null;
  /* once the entrance has played, hand transform back to the element (so tilt / hover work) */
  function release(t) { var d = 1100 + (parseInt(t.style.getPropertyValue('--i'), 10) || 0) * 55; setTimeout(function () { t.classList.remove('fa-rv', 'in'); t.style.removeProperty('--i'); }, d); }
  function observeAll() {
    $$('.fa-rv').forEach(function (el) {
      if (!io || reduce) { el.classList.add('in'); countIn(el); } else if (!el.__obs) { el.__obs = 1; io.observe(el); }
    });
  }

  /* ---------- count-up numbers ---------- */
  function fmt(n, dec) { return n.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }); }
  function countIn(host) {
    $$('[data-count], .stat-card .value', host.matches && host.matches('[data-count], .stat-card .value') ? host.parentNode : host).forEach(function (el) {
      if (el.__done || reduce) return;
      var raw = (el.textContent || '').trim(), suffix = el.getAttribute('data-suffix') || '', m;
      if (el.hasAttribute('data-count')) { m = [0, el.getAttribute('data-count')]; }
      else { m = raw.match(/^(\d[\d,]*(?:\.\d+)?)(%?)$/); if (m) suffix = m[2]; }
      if (!m) return;
      var end = parseFloat(String(m[1]).replace(/,/g, '')); if (isNaN(end) || end > 1e7) return;
      var dec = (String(m[1]).split('.')[1] || '').length, t0 = null, dur = 1100;
      el.__done = true;
      (function step(t) {
        if (t0 === null) t0 = t; var p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
        el.textContent = fmt(end * e, dec) + suffix; if (p < 1) requestAnimationFrame(step);
      })(performance.now());
    });
  }

  /* ---------- 3D tilt on cards (pointer devices only) ---------- */
  function tilt(el, max) {
    var raf = 0;
    el.addEventListener('pointermove', function (e) {
      if (e.pointerType === 'touch') return;
      var r = el.getBoundingClientRect(), px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(function () {
        el.style.setProperty('--ry', ((px - .5) * max * 2).toFixed(2) + 'deg');
        el.style.setProperty('--rx', ((.5 - py) * max * 2).toFixed(2) + 'deg');
        el.style.setProperty('--mx', (px * 100).toFixed(1) + '%'); el.style.setProperty('--my', (py * 100).toFixed(1) + '%');
        el.classList.add('is-tilting');
      });
    });
    el.addEventListener('pointerleave', function () {
      cancelAnimationFrame(raf); el.classList.remove('is-tilting');
      el.style.setProperty('--rx', '0deg'); el.style.setProperty('--ry', '0deg');
    });
  }

  /* ---------- pointer parallax for 3D scenes ---------- */
  function scene(el) {
    var layers = $$('[data-depth]', el), photo = $('.pa-photo', el), raf = 0;
    var host = el.classList.contains('pa-stage') ? (el.closest('.pa-hero') || el) : el;
    host.addEventListener('pointermove', function (e) {
      if (e.pointerType === 'touch') return;
      var r = host.getBoundingClientRect(), nx = (e.clientX - r.left) / r.width - .5, ny = (e.clientY - r.top) / r.height - .5;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(function () {
        if (photo) { photo.style.setProperty('--ty', (-8 + nx * 12).toFixed(2) + 'deg'); photo.style.setProperty('--tx', (3 - ny * 8).toFixed(2) + 'deg'); }
        layers.forEach(function (l) { var d = parseFloat(l.getAttribute('data-depth')) || 1;
          l.style.setProperty('--px', (nx * d * 14).toFixed(1) + 'px'); l.style.setProperty('--py', (ny * d * 10).toFixed(1) + 'px'); });
        var card = $('.auth-card'); if (card && el.classList.contains('pa-stage')) { card.style.setProperty('--cy', (nx * 3).toFixed(2) + 'deg'); card.style.setProperty('--cx', (-ny * 3).toFixed(2) + 'deg'); }
      });
    });
  }

  /* ---------- scroll-linked headline: words light up as you read ---------- */
  var lead = $('[data-words]'), spans = [];
  if (lead) {
    var txt = lead.textContent.trim().split(/\s+/); lead.textContent = '';
    txt.forEach(function (w) { var s = doc.createElement('span'); s.className = 'w'; s.textContent = w + ' '; lead.appendChild(s); spans.push(s); });
  }
  function words() {
    if (!spans.length) return;
    var r = lead.getBoundingClientRect(), vh = window.innerHeight;
    var p = Math.max(0, Math.min(1, (vh * .88 - r.top) / (vh * .62)));
    var n = Math.round(p * spans.length);
    spans.forEach(function (s, i) { s.classList.toggle('on', i < n); });
  }

  /* ---------- "how it works" storytelling ---------- */
  function story() {
    var items = $$('.st-steps li'), cards = $$('.st-card'); if (!items.length) return;
    var active = -1;
    function set(i) {
      if (i === active) return; active = i;
      items.forEach(function (li, k) { li.classList.toggle('on', k === i); });
      cards.forEach(function (c, k) {
        var d = k - i; c.classList.toggle('past', d < 0);
        if (d === 0) c.setAttribute('data-active', ''); else c.removeAttribute('data-active');
        c.style.setProperty('--d', Math.max(0, d)); c.style.zIndex = String(20 - Math.abs(d));
      });
    }
    set(0);
    if (!('IntersectionObserver' in window)) return;
    var so = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) set(items.indexOf(e.target)); });
    }, { rootMargin: '-42% 0px -42% 0px', threshold: 0 });
    items.forEach(function (li) { so.observe(li); });
  }

  /* ---------- upgrade local photos to real photographs when online ---------- */
  function upgradeImages() {
    $$('img[data-remote]').forEach(function (img) {
      var u = img.getAttribute('data-remote'), t = new Image();
      t.onload = function () { img.style.transition = 'opacity .5s'; img.style.opacity = '0'; setTimeout(function () { img.src = u; img.style.opacity = '1'; }, 160); };
      t.src = u;   // silent on failure: the bundled local photo stays
    });
    if (heroBg) {
      var role = body.classList.contains('hr') ? 'photo-1556761175-5973dc0f32e7' : body.classList.contains('emp') ? 'photo-1522071820081-009f0129c71c' : 'photo-1497366216548-37526070297c';
      var u = 'https://images.unsplash.com/' + role + '?auto=format&fit=crop&w=1600&q=60', t = new Image();
      t.onload = function () { heroBg.style.setProperty('--remote', 'url("' + u + '") center 40%/cover no-repeat'); };
      t.src = u;
    }
  }

  /* ---------- small helpers ---------- */
  function misc() {
    $$('[data-pw-toggle]').forEach(function (b) {
      b.addEventListener('click', function () {
        var i = b.parentNode.querySelector('input'); var show = i.type === 'password';
        i.type = show ? 'text' : 'password'; b.textContent = show ? 'Hide' : 'Show'; b.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      });
    });
    $$('[data-top]').forEach(function (a) { a.addEventListener('click', function (e) { e.preventDefault(); window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' }); var u = $('input[name=username]'); if (u) setTimeout(function () { u.focus(); }, 500); }); });
    var act = $('.sidebar .nav-item.active'); if (act && act.scrollIntoView) { var sb = $('.sidebar'); if (sb && sb.scrollTop < 8) { try { sb.scrollTop = Math.max(0, act.offsetTop - sb.clientHeight / 3); } catch (e) {} } }
  }

  function init() {
    tagAppItems(); observeAll(); misc();
    $$('.pa-hero .fa-rv, .st-lead').length;
    if (!reduce && fine) {
      $$('.stat-card').forEach(function (el) { tilt(el, 1.8); });
      $$('[data-tilt]').forEach(function (el) { tilt(el, 2.2); });
      /* Hero imagery is intentionally static: no high-frequency pointer parallax. */
    }
    story(); upgradeImages(); onScroll();
    var obs = $('.main'); if (obs && 'MutationObserver' in window) { /* pages that inject cards later (notifications, polls) */
      new MutationObserver(function (m) { var added = false; m.forEach(function (x) { if (x.addedNodes.length) added = true; }); if (added) { tagAppItems(); observeAll(); } })
        .observe(obs, { childList: true });
    }
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', init); else init();
})();
