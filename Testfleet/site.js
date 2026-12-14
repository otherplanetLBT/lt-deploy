/* site.js — test-fleet pages (testfleet.longboardtechnology.com)
   Self-contained by decision (AT Mini Test Fleet D-029). Provides:
     starfield on canvas.starfield and canvas.starfield-nav (the Tools look)
     TF.openForm(url, title, onClose) — a Tally form in the site's modal
   The starfield is a port of Tools/shared.js initStarfield (static stars,
   sinusoidal twinkle, density 1/6000, radius 0.2–1.6 px). */
(function () {
  'use strict';

  function initStarfield(canvas) {
    var ctx = canvas.getContext('2d');
    var w = 0, h = 0, stars = [];
    function init() {
      var r = canvas.getBoundingClientRect();
      var cw = Math.max(1, Math.floor(r.width)), ch = Math.max(1, Math.floor(r.height));
      if (canvas.width === cw && canvas.height === ch && stars.length) return;
      w = canvas.width = cw; h = canvas.height = ch;
      var n = Math.floor(w * h * 0.000167);
      stars = [];
      for (var i = 0; i < n; i++) {
        stars.push({ x: Math.random() * w, y: Math.random() * h,
          r: 0.2 + Math.random() * 1.4, a: Math.random(),
          tw: 0.001 + Math.random() * 0.004, p: Math.random() * Math.PI * 2 });
      }
    }
    var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    function frame(t) {
      ctx.clearRect(0, 0, w, h);
      for (var i = 0; i < stars.length; i++) {
        var s = stars[i];
        ctx.globalAlpha = s.a * (still ? 0.6 : 0.5 + 0.5 * Math.sin(t * s.tw + s.p));
        ctx.beginPath(); ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fillStyle = '#ffffff'; ctx.fill();
      }
      ctx.globalAlpha = 1;
      if (!still) requestAnimationFrame(frame);
    }
    if (window.ResizeObserver) new ResizeObserver(function () { init(); if (still) frame(0); }).observe(canvas);
    else { window.addEventListener('resize', init); init(); }
    requestAnimationFrame(frame);
  }

  // ── Tally form modal ───────────────────────────────────────────────────────
  var onCloseCb = null;
  function ensureModal() {
    var m = document.getElementById('tf-form-modal');
    if (m) return m;
    m = document.createElement('div');
    m.id = 'tf-form-modal';
    m.className = 'form-modal';
    m.innerHTML =
      '<div class="form-modal-backdrop" data-close></div>' +
      '<div class="form-modal-frame" role="dialog" aria-modal="true">' +
        '<div class="form-modal-header"><span class="form-modal-title"></span>' +
        '<button class="form-modal-close" type="button" data-close aria-label="Close">×</button></div>' +
        '<div class="form-modal-body"><iframe title="Form" loading="lazy"></iframe></div>' +
      '</div>';
    document.body.appendChild(m);
    m.querySelectorAll('[data-close]').forEach(function (el) { el.addEventListener('click', closeForm); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && m.classList.contains('visible')) closeForm();
    });
    onTally(function (ev, payload) {
      if (ev === 'Tally.FormHeightChanged' && payload && payload.height > 0) {
        m.querySelector('iframe').style.height = payload.height + 'px';
      }
    });
    return m;
  }
  function closeForm() {
    var m = document.getElementById('tf-form-modal');
    if (!m) return;
    m.classList.remove('visible');
    document.body.style.overflow = '';
    setTimeout(function () { m.querySelector('iframe').src = 'about:blank'; }, 250);
    var cb = onCloseCb; onCloseCb = null;
    if (cb) cb();
  }
  // tally.so/r/<id>?… → tally.so/embed/<id>?…&transparentBackground=1&dynamicHeight=1
  function embedUrl(formUrl) {
    var u = new URL(formUrl);
    u.pathname = u.pathname.replace('/r/', '/embed/');
    u.searchParams.set('transparentBackground', '1');
    u.searchParams.set('dynamicHeight', '1');
    u.searchParams.set('alignLeft', '1');
    return u.toString();
  }
  function openForm(formUrl, title, onClose) {
    var u;
    try { u = embedUrl(formUrl); } catch (e) { window.location.href = formUrl; return; }
    var m = ensureModal();
    m.querySelector('.form-modal-title').textContent = title || 'Form';
    m.querySelector('[role=dialog]').setAttribute('aria-label', title || 'Form');
    m.querySelector('iframe').src = u;
    onCloseCb = onClose || null;
    m.classList.add('visible');
    document.body.style.overflow = 'hidden';
  }

  // Tally posts { event, payload } to the parent, sometimes as a JSON string.
  function onTally(fn) {
    window.addEventListener('message', function (e) {
      if (!e || typeof e.origin !== 'string' || !/^https:\/\/tally\.so$/.test(e.origin)) return;
      var d = e.data;
      if (typeof d === 'string') { try { d = JSON.parse(d); } catch (_) { return; } }
      if (!d || typeof d.event !== 'string') return;
      fn(d.event, d.payload || {});
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('canvas.starfield, canvas.starfield-nav').forEach(initStarfield);
  });

  window.TF = { openForm: openForm, closeForm: closeForm, embedUrl: embedUrl, onTally: onTally };
})();
