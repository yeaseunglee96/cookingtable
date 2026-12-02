/* 공통 motion.js에서 생성. build_motion.cjs로 갱신하세요. */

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
