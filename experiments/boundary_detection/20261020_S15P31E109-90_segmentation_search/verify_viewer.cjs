// Execute saved controls against a minimal DOM; not a browser rendering test.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const path=process.argv[2],html=fs.readFileSync(path,'utf8');
const payload=html.match(/<script id="payload" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const elements=new Map(),created=[];
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.attributes={};this.value='';this.currentTime=0;this.textContent='';}
 setAttribute(k,v){assert(!['NaN','Infinity','undefined'].some(x=>String(v).includes(x)));this.attributes[k]=v;}
 appendChild(x){this.children.push(x);return x;}
 replaceChildren(){this.children=[];}
 getBoundingClientRect(){return {left:0,width:1200};}
}
const document={getElementById(id){if(!elements.has(id))elements.set(id,new Element(id));return elements.get(id);},createElement(tag){const e=new Element(tag);created.push(e);return e;},createElementNS(ns,tag){return this.createElement(tag);}};
document.getElementById('payload').textContent=payload;
document.getElementById('videoSelect').value='0';
const context={document,console,Set,Number,Object,Math,JSON};vm.createContext(context);vm.runInContext(script,context);
const data=JSON.parse(payload);let windows=0;
for(let i=0;i<data.videos.length;i++){
 const v=data.videos[i];elements.get('videoSelect').value=String(i);elements.get('videoSelect').onchange();
 assert.equal(elements.get('events').children.length,v.boundaries.length);
 for(const [start,end] of [[0,v.duration_s],[v.duration_s/2-1,v.duration_s/2+1],[v.duration_s-.01,v.duration_s]]){
  elements.get('start').value=start;elements.get('end').value=end;elements.get('start').onchange();windows++;
  const lines=elements.get('timeline').children.filter(n=>n.tag==='line'&&n.attributes['stroke-width']===2);
  const expected=Object.values(v.lanes).reduce((n,l)=>n+l.times.filter(t=>t>=start&&t<=end).length,0);
  assert.equal(lines.length,expected);
  for(const line of lines)assert(line.attributes.x1>=150-1e-8&&line.attributes.x1<=1170+1e-8);
 }
 elements.get('player').currentTime=v.duration_s/2;elements.get('near').onclick();
 assert.equal(Number(elements.get('start').value),Math.max(0,v.duration_s/2-10));
 if(v.boundaries.length){elements.get('events').children[0].children[0].children[0].onclick();assert.equal(elements.get('player').currentTime,v.boundaries[0].time_s);}
}
console.log(JSON.stringify({status:'passed',videos:data.videos.length,windows,scope:'minimal-DOM execution and tick placement; not browser rendering or playback validation'}));
