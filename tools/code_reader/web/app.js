'use strict';
// Story reader: prose first, pinned code on demand. Every server string is inserted with textContent.
const api='/api/code-reading/v1';
const el=id=>document.getElementById(id);
const M=window.ReaderMarkup,S=window.ReaderSyntax,card=el('card');
let lesson=null,checkInfo=new Map(),sources=new Map(),pinned=null,activeTerm=null,hoverTimer=0,hideTimer=0,cardTicket=0,spyFrame=0;
async function get(url){const r=await fetch(url);const data=await r.json();if(!r.ok)throw Error(data.error?.message||'읽기 실패');return data;}
function node(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;}
function showError(error){el('error').textContent=error.message;}
function source(id){
 if(!sources.has(id))sources.set(id,get(api+'/walkthroughs/'+encodeURIComponent(lesson.id)+'/sources/'+encodeURIComponent(id)).catch(e=>{sources.delete(id);throw e;}));
 return sources.get(id);
}
function base(path){return path.split('/').pop();}
function describe(src,start,end){
 const from=src.origin==='commit'?'커밋 '+src.commit.slice(0,10)+'의 파일':'체크아웃된 파일';
 return start+'–'+end+'행 · SHA-256 '+src.sha256.slice(0,12)+' · '+from+' · 읽기 전용';
}
function codeRows(src,start,end){
 // Lex the whole pinned slice so a sub-range keeps comment/string context.
 const coloured=S.lines(src.lines.map(l=>l.text).join('\n'),src.path),frag=document.createDocumentFragment();
 for(const {line,i} of M.pick(src,start,end)){
  const row=node('span','code-line'),num=node('span','line-number',String(line.number)),content=node('span','line-content');
  num.setAttribute('aria-hidden','true');row.dataset.line=String(line.number);
  for(const token of coloured[i])content.append(node('span','tok-'+token.kind,token.text));
  row.append(num,content);frag.append(row);
 }
 return frag;
}
/* A check point is never colour alone: the ⚠ sign, the kind words and the reason are all text. */
function kindsText(check){return check.kinds.map(M.kindLabel).join(' · ');}
function warnSign(){const s=node('span','warn-sign','⚠');s.setAttribute('aria-hidden','true');return s;}
function inline(parent,text){
 for(const t of M.inline(text)){
  if(t.kind==='term'){
   const b=node('button','term');b.type='button';b.dataset.ref=t.ref;b.setAttribute('aria-haspopup','dialog');b.setAttribute('aria-expanded','false');
   const check=t.check&&checkInfo.get(t.check);
   if(check){b.classList.add('check');b.id='chk-'+check.id;b.dataset.check=check.id;b.append(warnSign(),node('span','sr-only','확인 지점: '));}
   b.append(document.createTextNode(t.text));bindTerm(b);parent.append(b);
  }
  else if(t.kind==='code')parent.append(node('code','inline-code',t.text));
  else if(t.kind==='strong')parent.append(node('strong',null,t.text));
  else parent.append(document.createTextNode(t.text));
 }
 return parent;
}

/* Hover card: hover or focus previews, click pins, Esc / 닫기 / outside click closes. */
function place(term){
 const r=term.getBoundingClientRect(),w=Math.min(700,innerWidth-32);card.style.width=w+'px';
 const left=Math.max(scrollX+16,Math.min(r.left+scrollX,scrollX+innerWidth-w-16)),h=card.offsetHeight;
 const below=r.bottom+8+h<=innerHeight||r.top-8-h<0;
 card.style.left=left+'px';card.style.top=(below?r.bottom+scrollY+8:r.top+scrollY-8-h)+'px';
}
async function openCard(term,pin){
 const ref=M.parseRef(term.dataset.ref,lesson.sources);if(!ref)return;
 if(activeTerm&&activeTerm!==term)activeTerm.setAttribute('aria-expanded','false');
 activeTerm=term;pinned=pin?term:null;term.setAttribute('aria-expanded','true');card.classList.toggle('pinned',pin);
 const p=lesson.sources[ref.source];
 el('card-name').textContent=base(p.path);el('card-path').textContent=p.path;
 const check=term.dataset.check&&checkInfo.get(term.dataset.check);el('card-check').hidden=!check;
 if(check){el('card-check-kinds').textContent='확인 지점 · '+kindsText(check);el('card-check-reason').textContent=check.reason;}
 el('card-meta').textContent=ref.start+'–'+ref.end+'행 · 불러오는 중';el('card-code').replaceChildren();
 el('card-foot').textContent=pin?'고정됨 · Esc 또는 닫기로 닫습니다':'누르면 고정됩니다';
 card.hidden=false;place(term);
 const ticket=++cardTicket;
 try{const src=await source(ref.source);if(ticket!==cardTicket)return;el('card-code').replaceChildren(codeRows(src,ref.start,ref.end));el('card-meta').textContent=describe(src,ref.start,ref.end);place(term);}
 catch(e){if(ticket===cardTicket){el('card-meta').textContent='이 코드를 보여 줄 수 없습니다';el('card-code').replaceChildren(node('span','card-error',e.message));}}
}
function closeCard(){card.hidden=true;pinned=null;cardTicket++;if(activeTerm)activeTerm.setAttribute('aria-expanded','false');const t=activeTerm;activeTerm=null;return t;}
function hideSoon(){clearTimeout(hideTimer);hideTimer=setTimeout(()=>{if(!pinned&&!card.matches(':hover')&&!card.contains(document.activeElement))closeCard();},180);}
function bindTerm(b){
 b.addEventListener('mouseenter',()=>{clearTimeout(hideTimer);if(pinned)return;clearTimeout(hoverTimer);hoverTimer=setTimeout(()=>openCard(b,false),120);});
 b.addEventListener('mouseleave',()=>{clearTimeout(hoverTimer);if(!pinned)hideSoon();});
 b.addEventListener('focus',()=>{if(!pinned&&activeTerm!==b)openCard(b,false);});
 b.addEventListener('blur',()=>{if(!pinned)hideSoon();});
 b.addEventListener('click',()=>{clearTimeout(hoverTimer);if(pinned===b)closeCard();else openCard(b,true);});
}
card.addEventListener('mouseenter',()=>clearTimeout(hideTimer));
card.addEventListener('mouseleave',()=>{if(!pinned)hideSoon();});
el('card-close').onclick=()=>{const t=closeCard();if(t)t.focus({preventScroll:true});};
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!card.hidden){const t=closeCard();if(t)t.focus({preventScroll:true});}});
document.addEventListener('pointerdown',e=>{if(pinned&&!card.contains(e.target)&&!e.target.closest('.term'))closeCard();});
addEventListener('resize',()=>{if(!card.hidden&&activeTerm)place(activeTerm);});

/* Code blocks stay folded until asked for. */
function codeBlock(block){
 const ref=M.parseRef(block.ref,lesson.sources),p=lesson.sources[ref.source];
 const fig=node('figure','code-block'),toggle=node('button','code-toggle'),action=node('span','code-action','코드 펼치기');
 toggle.type='button';toggle.setAttribute('aria-expanded','false');
 const check=block.check&&checkInfo.get(block.check);
 if(check){
  fig.classList.add('check');toggle.id='chk-'+check.id;toggle.dataset.check=check.id;
  const banner=node('p','check-banner');banner.append(warnSign(),node('strong',null,'확인 지점 · '+kindsText(check)),node('span',null,check.reason));fig.append(banner);
 }
 toggle.append(node('span','code-file',base(p.path)),node('span','code-lines',ref.start+'–'+ref.end+'행'),action);fig.append(toggle);
 if(block.caption)fig.append(inline(node('figcaption','code-caption'),block.caption));
 const body=node('div','code-body');body.hidden=true;fig.append(body);
 toggle.onclick=async()=>{
  const open=body.hidden;body.hidden=!open;toggle.setAttribute('aria-expanded',String(open));action.textContent=open?'접기':'코드 펼치기';
  if(!open||body.childElementCount)return;
  body.append(node('p','code-meta','불러오는 중'));
  try{const src=await source(ref.source),pre=node('pre','block-code');pre.tabIndex=0;pre.setAttribute('aria-label',p.path+' 원본 코드');pre.append(codeRows(src,ref.start,ref.end));body.replaceChildren(node('p','code-meta',p.path+' · '+describe(src,ref.start,ref.end)),pre);}
  catch(e){body.replaceChildren(node('p','card-error',e.message));}
 };
 return fig;
}
function renderBlock(block){
 switch(block.type){
  case 'p':return inline(node('p'),block.text);
  case 'list':case 'flow':{const list=node(block.type==='flow'?'ol':'ul',block.type==='flow'?'flow':'bullets');for(const item of block.items)list.append(inline(node('li'),item));return list;}
  case 'callout':return inline(node('aside','callout tone-'+(block.tone||'note')),block.text);
  case 'code':return codeBlock(block);
  case 'facts':{const dl=node('dl','step-facts');for(const [k,v] of block.items)dl.append(node('dt',null,k),inline(node('dd'),v));return dl;}
  case 'qa':{const d=node('details','qa'),s=node('summary');s.append(node('span','qa-tag','확인 질문'),inline(node('span'),block.question));d.append(s,inline(node('p'),block.answer));return d;}
 }
 return node('p',null,'');
}
/* "이 자료의 확인 지점 N개": each item jumps to its place and focuses it, which also opens that code. */
function renderChecks(list,story){
 const titles=new Map(story.chapters.map((c,i)=>[c.id,String(i+1).padStart(2,'0')+' '+c.title.replace(/\[\[([^|\]]+)\|[^\]]+\]\]/g,'$1')]));
 el('checks').hidden=!list.length;el('checks-title').textContent='이 자료의 확인 지점 '+list.length+'개';
 el('check-list').replaceChildren(...list.map(c=>{
  const a=node('a','check-link');a.href='#chk-'+c.id;
  const kinds=node('span','check-kinds');kinds.append(warnSign(),document.createTextNode(kindsText(c)));
  a.append(kinds,node('span','check-reason',c.reason),node('span','check-where',titles.get(c.chapter)||''));
  a.onclick=e=>{const target=document.getElementById('chk-'+c.id);if(!target)return;e.preventDefault();
   history.replaceState(null,'',location.pathname+'#chk-'+c.id);target.scrollIntoView({block:'center'});target.focus({preventScroll:true});};
  const li=node('li');li.append(a);return li;
 }));
}
function render(){
 const story=M.storyFrom(lesson),issues=(lesson.issues||[]).map(i=>i.key),checks=M.checksFrom(story);
 checkInfo=new Map(checks.map(c=>[c.id,c]));
 closeCard();
 document.title=lesson.title+' · 코드 따라 읽기';
 el('eyebrow').textContent=(issues.length?issues.join(' · '):lesson.id)+(story.generated?' · 단계 자료에서 구성':'');
 el('title').textContent=lesson.title;
 el('lede').replaceChildren();if(story.lede)inline(el('lede'),story.lede);
 const files=new Set(Object.values(lesson.sources).map(s=>s.path));
 el('facts').replaceChildren();
 for(const [k,v] of [['기준 커밋',lesson.snapshot.head.slice(0,10)+(lesson.snapshot.dirty?' + 미커밋 변경':'')],['근거 파일',files.size+'개 · 코드 조각 '+Object.keys(lesson.sources).length+'개'],['자료 digest',lesson.snapshot.digest.slice(0,12)]])el('facts').append(node('dt',null,k),node('dd',null,v));
 el('chapters').replaceChildren();el('toc').replaceChildren();
 story.chapters.forEach((chapter,i)=>{
  const section=node('section','chapter');section.id='ch-'+chapter.id;
  section.append(node('p','kicker',String(i+1).padStart(2,'0')+(chapter.kicker?' · '+chapter.kicker:'')),inline(node('h2'),chapter.title));
  for(const block of chapter.blocks)section.append(renderBlock(block));
  el('chapters').append(section);
  // Collapsed, each chapter is only a short bar; the title text is shown when the panel opens.
  const a=node('a');a.href='#'+section.id;
  // The ⚠ count sits next to the bar so it shows while the strip is collapsed, too.
  const n=checks.filter(c=>c.chapter===chapter.id).length,count=node('span','toc-count');
  if(n){count.append(warnSign(),document.createTextNode(String(n)),node('span','sr-only',' (확인 지점 '+n+'개)'));count.title='확인 지점 '+n+'개';}
  a.append(node('span','toc-bar'),count,node('span','toc-text',chapter.title.replace(/\[\[([^|\]]+)\|[^\]]+\]\]/g,'$1')));
  const li=node('li');li.append(a);el('toc').append(li);
 });
 renderChecks(checks,story);
 el('limit-list').replaceChildren(...(lesson.limitations||[]).map(t=>inline(node('li'),t)));el('limits').hidden=!(lesson.limitations||[]).length;
 el('pin-note').textContent='코드는 SHA-256으로 고정돼 있어, 파일이 바뀌면 보여 주지 않습니다.';
 markCurrent();
 if(location.hash){const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));if(target)target.scrollIntoView();}
}
/* Mini table of contents: the chapter whose top has passed 30% of the viewport is current (the first one before any has). */
function markCurrent(){
 spyFrame=0;const line=innerHeight*0.3,sections=[...el('chapters').children];let current=sections[0];
 for(const s of sections)if(s.getBoundingClientRect().top<=line)current=s;
 for(const a of el('toc').querySelectorAll('a'))a.setAttribute('aria-current',String(!!current&&a.hash==='#'+current.id));
}
addEventListener('scroll',()=>{if(!spyFrame)spyFrame=requestAnimationFrame(markCurrent);},{passive:true});
addEventListener('resize',()=>{if(!spyFrame)spyFrame=requestAnimationFrame(markCurrent);});
// Hover or keyboard focus opens the panel (CSS); Esc closes it until the pointer leaves or focus comes back.
const toc=document.querySelector('.toc');
toc.addEventListener('keydown',e=>{if(e.key==='Escape'){toc.classList.add('shut');document.activeElement.blur();e.stopPropagation();}});
// A fresh pointer entry reopens it even after a keyboard Esc (the pointer never left in that case).
toc.addEventListener('mouseenter',()=>toc.classList.remove('shut'));
toc.addEventListener('mouseleave',()=>toc.classList.remove('shut'));
toc.addEventListener('focusin',()=>toc.classList.remove('shut'));
toc.addEventListener('click',e=>{if(e.target.closest('a')){toc.classList.add('shut');e.target.closest('a').blur();}});
async function selectLesson(id){
 try{el('error').textContent='';lesson=await get(api+'/walkthroughs/'+encodeURIComponent(id));sources=new Map();el('lessons').value=id;
  if(location.pathname!=='/read/'+id)history.replaceState(null,'','/read/'+id+location.hash);render();}
 catch(e){showError(e);}
}
el('lessons').onchange=e=>{history.replaceState(null,'','/read/'+e.target.value);scrollTo(0,0);selectLesson(e.target.value);};
(async()=>{
 try{
  const health=await get(api+'/health');if(health.site?.brand)el('brand').textContent=health.site.brand;
  const {items,errors=[]}=await get(api+'/walkthroughs');
  for(const item of items){const o=node('option',null,item.id+' · '+item.title);o.value=item.id;el('lessons').append(o);}
  for(const bad of errors){const o=node('option',null,bad.id+' · 열 수 없음 ('+bad.code+')');o.disabled=true;el('lessons').append(o);}
  const key=decodeURIComponent(location.pathname.split('/')[2]||'')||items[0]?.id;
  if(key)await selectLesson(key);else showError(Error('등록된 읽기 자료가 없습니다.'));
 }catch(e){showError(e);}
})();
