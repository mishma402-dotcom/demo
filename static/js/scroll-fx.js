/* Scroll effects. Content stays visible if this script fails or motion is reduced. */
(function(){
  'use strict';
  if(!('IntersectionObserver' in window) || !document.body.animate) return;
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  var groups=[
    ['.st-people img',{opacity:0,clipPath:'inset(100% 0 0 0)',scale:'1.18'},{opacity:1,clipPath:'inset(0 0 0 0)',scale:'1'},900],
    ['.st-stat, .main .stat-card',{opacity:0,translate:'0 44px',scale:'.92'},{opacity:1,translate:'0 0',scale:'1'},700],
    ['.st-title, .st-steps li h3',{opacity:0,translate:'-48px 0'},{opacity:1,translate:'0 0'},750],
    ['.st-role-img, .st-ph img',{opacity:0,scale:'1.2'},{opacity:1,scale:'1'},1000],
    ['.st-checks li, .st-pills span',{opacity:0,translate:'56px 0'},{opacity:1,translate:'0 0'},650],
    ['.main .card, .main .panel, .main .table-wrap',{opacity:0,translate:'0 36px'},{opacity:1,translate:'0 0'},650]
  ];
  var io=new IntersectionObserver(function(entries){
    var n=0;
    entries.forEach(function(e){
      if(!e.isIntersecting) return;
      var fx=e.target._fx; io.unobserve(e.target);
      fx.anim.effect.updateTiming({delay:Math.min(n++,6)*90});
      fx.anim.play();
      fx.anim.onfinish=function(){fx.anim.cancel();};
    });
  },{threshold:0.05});
  groups.forEach(function(g){
    document.querySelectorAll(g[0]).forEach(function(el){
      if(el._fx) return;
      var a=el.animate([g[1],g[2]],{duration:g[3],easing:'cubic-bezier(.2,.8,.2,1)',fill:'both'});
      a.pause(); el._fx={anim:a};
      /* clipped images report no visible area, so watch their card instead */
      var target=el.matches('.st-people img')?el.parentNode:el;
      target._fx=el._fx; io.observe(target);
    });
  });
  /* glowing progress line at the top */
  var bar=document.createElement('div'); bar.className='cy-scroll'; bar.setAttribute('aria-hidden','true');
  document.body.appendChild(bar);
  var waiting=false;
  function paint(){
    var h=document.documentElement.scrollHeight-innerHeight;
    bar.style.transform='scaleX('+(h>0?Math.min(scrollY/h,1):0)+')'; waiting=false;
  }
  addEventListener('scroll',function(){if(!waiting){waiting=true;requestAnimationFrame(paint);}},{passive:true});
  paint();
})();
