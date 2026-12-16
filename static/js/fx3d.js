/* FaceAttend — calm motion layer (loaded with `defer` on every page).
   What remains:
   - one soft page fade-in
   - window.CAFX sound feedback for the face scanner (tick / success / error)
   What was removed (by design, to keep the UI calm):
   - 3D particle background canvas, hero globes, satellites
   - card tilt + glare, magnetic buttons, pointer parallax
   - page-leave interception (links navigate instantly again)
   - scroll progress bar and sticky-glass topbar effects                 */
(function () {
  'use strict';
  var doc = document, body = doc.body;
  if (!body) return;
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* soft page fade-in (opacity only) */
  function pageFade() {
    body.classList.add('fx-ready');
  }

  /* ------------------------------------------------------------ feedback API for scanners */
  var actx = null;
  function audio() {
    try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); if (actx.state === 'suspended') actx.resume(); }
    catch (e) { actx = null; }
    return actx;
  }
  function tone(freq, start, dur, vol, type) {
    var ac = audio(); if (!ac) return;
    var o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime + start;
    o.type = type || 'sine'; o.frequency.setValueAtTime(freq, t);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(vol, t + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g); g.connect(ac.destination); o.start(t); o.stop(t + dur + 0.05);
  }
  window.CAFX = {
    tick: function () { tone(1320, 0, .07, .035, 'sine'); },
    success: function () { tone(659.25, 0, .4, .08); tone(987.77, .09, .5, .07); },
    error: function () { tone(330, 0, .25, .07, 'triangle'); tone(247, .16, .35, .06, 'triangle'); }
  };

  function init() {
    try { pageFade(); } catch (e) {}
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', init); else init();
})();
