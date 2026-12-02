'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const motion=require('../reports/md_report/motion.js');
function harness(reduced=false){
 let id=0;const timers=new Map(),listeners=new Set();
 const classes=()=>({set:new Set(),add(...keys){keys.forEach(k=>this.set.add(k));},remove(...keys){keys.forEach(k=>this.set.delete(k));},toggle(k,on){on?this.set.add(k):this.set.delete(k);}});
 const node=()=>({children:[],attrs:{},handlers:{},classList:classes(),setAttribute(k,v){this.attrs[k]=v;},addEventListener(k,v){this.handlers[k]=v;},append(...items){this.children.push(...items);},remove(){this.removed=true;}});
 const steps=[1,2,3,4].map(n=>Object.assign(node(),{dataset:{step:String(n)},getAttribute:()=>`단계 ${n}`}));
 const figure=Object.assign(node(),{dataset:{motionId:'example',motionControls:'start'},querySelectorAll:()=>steps,prepend(item){this.children.unshift(item);}});
 const document={hidden:false,querySelectorAll:()=>[figure],createElement:node};
 const preference={matches:reduced,addEventListener:(_,fn)=>listeners.add(fn),removeEventListener:(_,fn)=>listeners.delete(fn)};
 const ctx={window:{},document,matchMedia:()=>preference,setInterval(fn,ms){const key=++id;timers.set(key,{fn,ms});return key;},clearInterval:key=>timers.delete(key)};
 vm.runInNewContext(motion.runtime,ctx);
 return {api:ctx.window.ReportMotion,figure,document,steps,timers,listeners,preference,controls:()=>figure.children.filter(n=>!n.removed).at(0),tick(){for(const timer of [...timers.values()])timer.fn();}};
}
test('automatic steps pause, move manually, survive remount and release all timers/listeners',()=>{
 const h=harness();assert.equal(h.timers.size,1);assert.equal([...h.timers.values()][0].ms,1800);
 h.tick();assert.equal(h.api.capture().example.current,1);
 h.controls().children[0].handlers.click();assert.equal(h.timers.size,0);
 h.controls().children[2].handlers.click();assert.equal(h.api.capture().example.current,2);
 const state=h.api.capture();assert.equal(state.example.playing,false);
 h.api.destroy();assert.equal(h.timers.size,0);assert.equal(h.listeners.size,0);
 h.api.mount(h.document,state);assert.equal(h.api.capture().example.current,2);assert.equal(h.timers.size,0);
 h.api.mount();assert.equal(h.figure.children.filter(x=>!x.removed).length,1);
 h.api.destroy();assert.equal(h.listeners.size,0);
});
test('reduced motion starts paused and a preference change stops automatic playback',()=>{
 const h=harness(true);assert.equal(h.timers.size,0);
 h.controls().children[2].handlers.click();assert.equal(h.api.capture().example.current,1);
 h.controls().children[0].handlers.click();assert.equal(h.timers.size,1);
 for(const listener of h.listeners)listener({matches:true});assert.equal(h.timers.size,0);
});
test('a hidden document does not advance its explanatory step',()=>{
 const h=harness();h.document.hidden=true;h.tick();assert.equal(h.api.capture().example.current,0);
 h.document.hidden=false;h.tick();assert.equal(h.api.capture().example.current,1);h.api.destroy();
});
test('dashboard assets are generated from the shared runtime without a private implementation',()=>{
 assert.equal(fs.readFileSync(require.resolve('./motion.generated.js'),'utf8').split('\n').slice(1).join('\n'),motion.runtime);
 assert.equal(fs.readFileSync(require.resolve('./motion.generated.css'),'utf8').split('\n').slice(1).join('\n'),motion.css);
 assert.ok(motion.script.includes(motion.runtime));
});
