/* Story markup: [[term|source_id:12-18]], [[term|source_id:12-18|!check-id]] (check point), `code`, **bold**. Output is plain token objects; the page renders them with textContent only. */
(function(root){
 'use strict';
 const TERM=/\[\[([^\[\]|\n]{1,160})\|([a-z0-9-]+(?::\d+(?:-\d+)?)?)(?:\|!([a-z0-9-]{1,60}))?\]\]/g;
 const KINDS={security:'보안','data-write':'데이터 쓰기',limit:'한도',failure:'실패 처리'};
 function parseRef(ref,sources){
  const m=/^([a-z0-9-]+)(?::(\d+)(?:-(\d+))?)?$/.exec(ref||'');if(!m)return null;
  const pinned=sources&&sources[m[1]];if(sources&&!pinned)return null;
  const start=m[2]?Number(m[2]):pinned?pinned.start_line:null;
  const end=m[3]?Number(m[3]):m[2]?start:pinned?pinned.end_line:null;
  return {source:m[1],start,end};
 }
 function marks(text,out){
  // `code` first so ** inside code stays literal.
  const re=/`([^`\n]+)`|\*\*([^*\n]+)\*\*/g;let last=0,m;
  while((m=re.exec(text))){if(m.index>last)out.push({kind:'text',text:text.slice(last,m.index)});out.push(m[1]!==undefined?{kind:'code',text:m[1]}:{kind:'strong',text:m[2]});last=re.lastIndex;}
  if(last<text.length)out.push({kind:'text',text:text.slice(last)});
 }
 function inline(text){
  const out=[];let last=0,m;TERM.lastIndex=0;
  while((m=TERM.exec(text))){if(m.index>last)marks(text.slice(last,m.index),out);out.push(m[3]?{kind:'term',text:m[1],ref:m[2],check:m[3]}:{kind:'term',text:m[1],ref:m[2]});last=TERM.lastIndex;}
  if(last<text.length)marks(text.slice(last),out);
  return out;
 }
 function slug(value,i){const s=String(value).toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,40);return 'step-'+(i+1)+(s?'-'+s:'');}
 /** Walkthroughs written before `story` existed are shown as one chapter per step, with the same evidence. */
 function storyFrom(lesson){
  if(lesson.story)return lesson.story;
  return {generated:true,lede:lesson.summary,chapters:lesson.steps.map((s,i)=>{
   const blocks=[{type:'p',text:s.explanation}];
   const facts=[['들어오는 값',s.input],['나가는 값',s.output],['이 변경이 필요한 이유',s.reason]].filter(f=>f[1]);
   if(facts.length)blocks.push({type:'facts',items:facts});
   for(const id of s.source_ids)blocks.push({type:'code',ref:id});
   blocks.push({type:'qa',question:s.question,answer:s.answer});
   return {id:slug(s.id,i),kicker:'단계 '+(i+1),title:s.title.replace(/^\d+\.\s*/,''),blocks};
  })};
 }
 /** Check points in reading order: [{id, kinds, reason, chapter}] — where each one sits decides its number and chapter. */
 function checksFrom(story){
  const declared=new Map((story.checks||[]).map(c=>[c.id,c])),out=[];
  const scan=(text,chapter)=>{if(typeof text!=='string')return;let m;TERM.lastIndex=0;while((m=TERM.exec(text)))if(m[3]&&declared.has(m[3]))out.push({...declared.get(m[3]),chapter});};
  for(const ch of story.chapters){
   scan(ch.title,ch.id);
   for(const b of ch.blocks){
    for(const t of [b.text,b.caption,b.question,b.answer,...(b.items||[])])scan(t,ch.id);
    if(b.type==='code'&&b.check&&declared.has(b.check))out.push({...declared.get(b.check),chapter:ch.id});
   }
  }
  return out;
 }
 function kindLabel(kind){return KINDS[kind]||kind;}
 /** Rows of a pinned slice that fall inside [start,end]; the slice keeps whole-range lexing context. */
 function pick(source,start,end){return source.lines.map((line,i)=>({line,i})).filter(x=>x.line.number>=start&&x.line.number<=end);}
 const api={parseRef,inline,storyFrom,pick,checksFrom,kindLabel};if(typeof module==='object'&&module.exports)module.exports=api;else root.ReaderMarkup=api;
})(typeof window==='object'?window:{});
