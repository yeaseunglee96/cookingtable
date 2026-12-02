// Self-contained progressive enhancement. Content stays visible without JavaScript.
"use strict";
const css = `
.motion-controls{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:12px 0;font:14px/1.5 sans-serif}
.motion-controls button{font:inherit;color:var(--ink);background:var(--paper,var(--bg));border:1px solid var(--line);border-radius:5px;padding:6px 12px;cursor:pointer}
.motion-controls button:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
figure [data-step]{transition:opacity .3s,filter .3s}
figure.motion-running [data-step]{opacity:1}
figure.motion-running [data-step].motion-active rect{fill:#eee5ff;stroke:#8050d0;stroke-width:2.5;filter:drop-shadow(0 0 2px #c8adeb)}
figure.motion-running .flow-line{stroke-dasharray:8 7;animation:report-flow 1.2s linear infinite}
figure.motion-paused .flow-line{animation-play-state:paused}
@keyframes report-flow{to{stroke-dashoffset:-30}}
@media(prefers-reduced-motion:reduce){figure [data-step]{transition:none}figure .flow-line{animation:none!important}}
@media print{.motion-controls{display:none}figure [data-step]{opacity:1!important;filter:none!important}figure .flow-line{animation:none!important}}
`;
const runtime = `
(()=>{'use strict';
const preference=matchMedia('(prefers-reduced-motion: reduce)');
const controllers=new WeakMap();
function figures(root){return root?[...(root.querySelectorAll('figure'))]:[];}
function mount(root=document,saved={}){figures(root).forEach((figure,index)=>{
 if(controllers.has(figure))return;
 const nodes=[...figure.querySelectorAll('[data-step]')];
 const steps=[...new Set(nodes.map(n=>n.dataset.step))].sort((a,b)=>Number(a)-Number(b));
 if(!steps.length)return;
 const key=figure.dataset.motionId||figure.id||String(index),prior=saved[key];
 let current=Math.min(steps.length-1,Math.max(0,prior?.current||0)),timer=null,playing=false;
 const controls=document.createElement('div');controls.className='motion-controls';
 const toggle=document.createElement('button');toggle.type='button';
 const previous=document.createElement('button');previous.type='button';previous.textContent='이전 단계';
 const next=document.createElement('button');next.type='button';next.textContent='다음 단계';
 const status=document.createElement('span');status.setAttribute('role','status');status.setAttribute('aria-live','off');
 controls.append(toggle,previous,next,status);if(figure.dataset.motionControls==='start')figure.prepend(controls);else figure.append(controls);
 function draw(){nodes.forEach(n=>n.classList.toggle('motion-active',n.dataset.step===steps[current]));status.textContent=(current+1)+' / '+steps.length+' · '+(nodes.find(n=>n.dataset.step===steps[current]).getAttribute('data-label')||'흐름 단계');}
 function stop(){clearInterval(timer);timer=null;playing=false;figure.classList.add('motion-paused');toggle.textContent='재생';toggle.setAttribute('aria-pressed','false');}
 function start(){stop();playing=true;status.setAttribute('aria-live','off');figure.classList.add('motion-running');figure.classList.remove('motion-paused');toggle.textContent='일시정지';toggle.setAttribute('aria-pressed','true');timer=setInterval(()=>{if(!document.hidden){current=(current+1)%steps.length;draw();}},1800);}
 toggle.addEventListener('click',()=>playing?stop():start());
 function move(delta){stop();status.setAttribute('aria-live','polite');figure.classList.add('motion-running');current=(current+delta+steps.length)%steps.length;draw();}
 previous.addEventListener('click',()=>move(-1));next.addEventListener('click',()=>move(1));
 const onPreference=e=>{if(e.matches)stop();};preference.addEventListener('change',onPreference);
 controllers.set(figure,{key,state:()=>({current,playing}),dispose:()=>{stop();preference.removeEventListener('change',onPreference);controls.remove();figure.classList.remove('motion-running','motion-paused');nodes.forEach(n=>n.classList.remove('motion-active'));}});
 draw();if(preference.matches||prior?.playing===false||figure.dataset.motionAutoplay==='false')stop();else start();
});}
function capture(root=document){const saved={};for(const figure of figures(root)){const c=controllers.get(figure);if(c)saved[c.key]=c.state();}return saved;}
function destroy(root=document){for(const figure of figures(root)){const c=controllers.get(figure);if(c){c.dispose();controllers.delete(figure);}}}
window.ReportMotion={mount,capture,destroy};mount();
})();
`;
const script='<script>'+runtime+'</script>';
module.exports={css,script,runtime};
