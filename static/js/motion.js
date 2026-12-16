/* FaceAttend motion: gentle count-up for stat numbers only.
   Button ripples and scroll-reveal animation were removed to keep the UI calm. */
(function(){
  'use strict';
  var reduce=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function countUp(el){
    var txt=(el.textContent||'').trim();
    if(!/^\d[\d,]*$/.test(txt))return;
    var end=parseInt(txt.replace(/,/g,''),10);
    if(!isFinite(end)||end<2||end>1e7)return;
    var t0=null,dur=700;
    function step(ts){
      if(t0===null)t0=ts;
      var p=Math.min((ts-t0)/dur,1),v=Math.round(end*(1-Math.pow(1-p,3)));
      el.textContent=v.toLocaleString('en-US');
      if(p<1)requestAnimationFrame(step);else el.textContent=txt;
    }
    el.textContent='0';requestAnimationFrame(step);
  }
  function init(){
    document.body.classList.add('ca-ready');
    if(reduce)return;
    document.querySelectorAll('.stat-card .value,.grid-cards .stat-card b,[data-count]').forEach(countUp);
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
