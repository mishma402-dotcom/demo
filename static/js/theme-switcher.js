(function(){
  'use strict';
  var key='faceattend-theme-v2';
  var allowed=['light','dark','blue','purple','red','gold'];
  function apply(theme){
    if(allowed.indexOf(theme)<0) theme='dark';
    document.body.setAttribute('data-theme',theme);
    document.querySelectorAll('[data-theme-choice]').forEach(function(btn){
      btn.setAttribute('aria-pressed',String(btn.getAttribute('data-theme-choice')===theme));
    });
    try{localStorage.setItem(key,theme);}catch(e){}
  }
  var saved='dark';
  try{saved=localStorage.getItem(key)||'dark';}catch(e){}
  apply(saved);
  var trigger=document.querySelector('[data-theme-trigger]');
  var menu=document.querySelector('[data-theme-menu]');
  if(!trigger||!menu)return;
  menu.hidden=true;
  menu.style.display='none';
  trigger.setAttribute('aria-expanded','false');
  trigger.addEventListener('click',function(){
    var opening=menu.hidden;menu.hidden=!opening;menu.style.display=opening?'block':'none';trigger.setAttribute('aria-expanded',String(opening));
  });
  menu.querySelectorAll('[data-theme-choice]').forEach(function(btn){
    btn.addEventListener('click',function(){apply(btn.getAttribute('data-theme-choice'));menu.hidden=true;menu.style.display='none';trigger.setAttribute('aria-expanded','false');});
  });
  document.addEventListener('click',function(e){if(!e.target.closest('.theme-control')){menu.hidden=true;menu.style.display='none';trigger.setAttribute('aria-expanded','false');}});
  document.addEventListener('keydown',function(e){if(e.key==='Escape'){menu.hidden=true;menu.style.display='none';trigger.setAttribute('aria-expanded','false');}});
})();