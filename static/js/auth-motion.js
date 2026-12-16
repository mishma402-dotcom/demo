/* FaceAttend: sign-in overlay on submit (calm, no pointer-tilt scenes). */
(function(){
  'use strict';
  document.querySelectorAll('.auth-card form').forEach(function(form){
    form.addEventListener('submit',function(e){
      if(e.defaultPrevented||!form.checkValidity())return;
      var overlay=document.querySelector('.signin-transition');
      if(overlay&&form.dataset.overlay){var m=overlay.querySelector('.signin-message');if(m)m.textContent=form.dataset.overlay;
        var sm=overlay.querySelector('.signin-submessage');if(sm)sm.textContent=form.dataset.overlaySub||'';}
      var button=form.querySelector('button[type="submit"]');
      if(button){button.disabled=true;button.setAttribute('aria-busy','true');}
      if(overlay){overlay.classList.add('is-visible');overlay.setAttribute('aria-hidden','false');}
    });
  });
})();
