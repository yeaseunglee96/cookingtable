'use strict';
const scenes = [
  {
    "name": "앱 소개",
    "eyebrow": "쿠킹테이블",
    "title": "요리 영상을 올리면<br>AI가 조리 단계를 정리합니다",
    "description": "평소의 요리를 영상으로 남기고,<br>AI가 정리한 조리 단계를 확인하는 앱입니다.",
    "action": "요리 영상부터 보기",
    "note": "앱의 목적을 먼저 소개합니다. 다음에는 이 이야기에서 사용할 조리 영상만 크게 보여줍니다. 이용 흐름은 설명용 HTML 시안이며 실제 촬영·전송·판독 결과는 뒤의 실제 앱 시연에서 구분합니다.",
    "duration": 10000
  },
  {
    "name": "요리 과정 촬영",
    "eyebrow": "촬영하기",
    "title": "평소처럼 요리하고<br>휴대폰으로 찍습니다",
    "description": "손과 조리 도구가 보이도록 휴대폰을 거치하고,<br>요리 과정을 영상으로 남깁니다.",
    "action": "촬영한 영상 올리기",
    "note": "촬영 화면의 모습을 설명합니다. 이 HTML은 기존 조리 영상을 재생하며 카메라를 켜거나 녹화하지 않습니다.",
    "duration": 10000
  },
  {
    "name": "촬영한 영상 선택",
    "eyebrow": "영상 올리기",
    "title": "촬영을 마친 영상을<br>앱에서 선택합니다",
    "description": "방금 찍은 영상이나 저장해 둔 파일을 고르면,<br>앱이 그 영상을 읽어 조리 단계를 정리합니다.",
    "action": "AI가 정리하는 과정 보기",
    "note": "파일을 앱에 넣는 이용 단계입니다. 이 장면에는 실제 업로드 완료나 전송 속도를 나타내는 진행률을 사용하지 않습니다.",
    "duration": 10000
  },
  {
    "name": "AI의 조리 단계 정리",
    "eyebrow": "AI가 영상 읽기",
    "title": "AI가 요리 동작을<br>순서대로 정리합니다",
    "description": "영상에서 뽑은 사진을 읽어,<br>어떤 요리 동작이 이어지는지 정리합니다.",
    "action": "단계와 영상 함께 보기",
    "note": "같은 20~30초 클립에서 20·23·28초 사진만 사용합니다. 화면의 단계명은 확인 동작을 설명하기 위해 사람이 붙인 예시이며 실제 모델 판독 결과가 아닙니다.",
    "duration": 11000
  },
  {
    "name": "조리 단계와 해당 장면 확인",
    "eyebrow": "정리된 내용 확인하기",
    "title": "단계를 누르면<br>그 장면을 다시 봅니다",
    "description": "조리 단계와 영상 속 장면을 함께 확인합니다.<br>오른쪽 항목을 누르면 해당 시점에서 멈춥니다.",
    "action": null,
    "note": "선택은 검수 완료가 아니라 영상 위치 선택입니다. 원본 20·23·28초에 해당하는 클립의 0·3·8초에서 일시정지합니다. 이 시안에는 단계 수정 기능을 새로 만들지 않았습니다.",
    "duration": 0,
    "hold": true
  },
  {
    "name": "짧은 영상으로 공유할 화면",
    "eyebrow": "요리 기록 공유하기",
    "title": "내 요리 기록을<br>짧은 영상으로 공유합니다",
    "description": "요리 기록을 짧은 세로 영상으로 보여주고,<br>다른 사람과 공유하는 화면입니다.",
    "action": null,
    "note": "공유 화면 예시를 확인하는 장면입니다. 화면 확인 버튼은 실제 게시 요청을 보내지 않으며, 자동 편집이나 자막 생성이 구현됐다는 뜻도 아닙니다. 확인 뒤 발표자가 다음 장면으로 진행합니다.",
    "duration": 0,
    "hold": true
  },
  {
    "name": "참여 기록과 보상 화면 구상",
    "eyebrow": "참여 보상 화면 구상",
    "title": "참여 기록과 보상을<br>한곳에서 확인합니다",
    "description": "나의 요리 기록과 참여 보상 내역을<br>함께 찾을 수 있도록 구성한 화면입니다.",
    "action": "실제 앱으로 처리해 보기",
    "note": "보상 내역을 소개하는 화면 구상입니다. 지급액과 지급 조건을 임의로 만들지 않으며, 쇼츠 공유가 보상을 발생시킨다는 연결을 하지 않습니다.",
    "duration": 10000
  },
  {
    "name": "촬영 버튼을 찾기 쉬운 화면",
    "eyebrow": "처음 쓰는 사람을 위한 화면",
    "title": "첫 화면에서<br>촬영 버튼을 찾게 합니다",
    "description": "촬영을 시작할 위치가 눈에 들어오도록,<br>버튼을 크게 배치한 화면 구성을 비교합니다.",
    "action": "캐릭터가 돕는 순간 보기",
    "note": "기존 앱 화면과 촬영 버튼을 넓힌 시안을 비교합니다. 금액과 미션 같은 다른 정보는 가리고 실제 촬영 영역만 같은 크기로 보여줍니다. 사용성 시험을 완료했다는 주장은 하지 않습니다.",
    "duration": 11000
  },
  {
    "name": "캐릭터를 사용하는 세 순간",
    "eyebrow": "캐릭터가 하는 일",
    "title": "셰프 캐릭터가<br>촬영과 기록을 돕습니다",
    "description": "촬영 방법을 알려주고, 다시 시도할 때 돕고,<br>기록을 마치면 함께 축하하도록 구성했습니다.",
    "action": null,
    "note": "캐릭터의 세 역할을 상황과 연결한 설계안입니다. 새 오류 처리 기능이나 캐릭터의 실제 지능을 구현한 것으로 설명하지 않습니다.",
    "duration": 11000
  },
  {
    "name": "요리 영상에서 나의 기록으로",
    "eyebrow": "쿠킹테이블",
    "title": "요리 영상 한 편이<br>나의 조리 기록이 됩니다",
    "description": "촬영한 영상을 올리고,<br>AI가 정리한 단계를 확인해 기록으로 남깁니다.",
    "action": null,
    "note": "처음의 영상이 조리 기록으로 이어지는 핵심 흐름으로 끝냅니다. 공유·보상을 필수적인 지급 관계로 연결하지 않습니다.",
    "duration": 9000
  },
  {
    "name": "조리 영상만 보기",
    "eyebrow": "",
    "title": "",
    "description": "",
    "action": null,
    "note": "앞에서 소개한 실제 조리 영상을 글자 없이 보여줍니다. 수동 바로가기로 들어온 경우 이전 발표 장면으로 돌아갑니다.",
    "duration": 0,
    "hold": true
  },
  {
    "name": "실제 앱 처리 시연",
    "eyebrow": "",
    "title": "",
    "description": "",
    "action": null,
    "note": "주방 영상 보기 또는 저장 영상 준비, 실제 앱에서 촬영 완료 파일 선택·처리, 해당 앱 탭·창 화면 공유의 순서입니다. 영상 수신에서 판독 API로 자동 전달하지 않습니다.",
    "duration": 0,
    "hold": true
  }
];
const sceneOrder=[0,10,1,2,3,4,5,6,11,7,8,9];
const $ = id => document.getElementById(id);
const deck=$('deck'), video=$('cookingVideo'), copy=$('copy');
const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
let scene=0, playing=false, timer=null, transitionTimer=null, animationTimer=null, recordTimer=null, paused=reduced.matches, published=false,stageReturn=null;
function schedule(){clearTimeout(timer);if(scenes[scene].hold){playing=false;$('autoButton').textContent='자동 재생';$('autoButton').setAttribute('aria-pressed','false');return;}if(playing)timer=setTimeout(()=>{if(sceneOrder.indexOf(scene)===sceneOrder.length-1){setAuto(false);return;}nextScene();},scenes[scene].duration);}
function nextScene(){if([10,11].includes(scene)&&stageReturn!==null){const target=stageReturn;stageReturn=null;go(target);return;}stageReturn=null;go(sceneOrder[Math.min(sceneOrder.indexOf(scene)+1,sceneOrder.length-1)]);}
function openStage(target){if(![10,11].includes(scene))stageReturn=scene;setAuto(false);go(target);}
function stageExitLabel(){return stageReturn===null?(scene===10?'촬영 흐름으로 계속':'화면 설계로 계속'):'원래 발표 장면으로 돌아가기';}
function previousScene(){if([10,11].includes(scene)&&stageReturn!==null){nextScene();return;}go(sceneOrder[Math.max(sceneOrder.indexOf(scene)-1,0)]);}
function setAuto(value){playing=value;$('autoButton').textContent=value?'자동 정지':'자동 재생';$('autoButton').setAttribute('aria-pressed',String(value));schedule();}
function syncMotion(){deck.classList.toggle('motion-paused',paused);$('motionButton').textContent=paused?'영상 재생':'영상 정지';$('motionButton').setAttribute('aria-pressed',String(paused));if(paused||![0,1,2,5].includes(scene))video.pause();else video.play().catch(()=>{paused=true;deck.classList.add('motion-paused');$('motionButton').textContent='영상 재생';$('motionButton').setAttribute('aria-pressed','true');});}
function syncSections(){const map={'.processing':scene===3,'.review':scene===4,'.publish-panel':scene===5,'.reward':scene===6,'.accessibility':scene===7,'.character-cast':scene===8,'.ending-flow':scene===9,'.guide-character':scene===1,'.intro-caption':scene===0,'.continuity':scene===2||scene===3,'.camera-overlay':scene===1,'.upload-overlay':scene===2,'.shorts-overlay':scene===5,'.phone-top':scene===1||scene===5,'.phone-bottom':scene===1||scene===5,'.media-stage':[0,1,2,4,5].includes(scene)};for(const [selector,visible]of Object.entries(map)){const el=document.querySelector(selector);el.inert=!visible;el.setAttribute('aria-hidden',String(!visible));}$('mediaTag').textContent='선택한 요리 영상';}
function render(){syncSections();const s=scenes[scene];document.querySelector('.edition').textContent=scene<=5?'앱 사용 흐름 예시':scene===6?'참여 보상 화면 구상':scene===7||scene===8?'화면과 캐릭터 설계':'쿠킹테이블';$('eyebrow').textContent=s.eyebrow;$('headline').innerHTML=s.title;$('description').innerHTML=s.description;$('sceneAction').hidden=!s.action;$('sceneAction').innerHTML=s.action?s.action+' <span aria-hidden="true">→</span>':'';$('noteText').textContent=s.note;$('chapterNumber').textContent=String(scene).padStart(2,'0');const position=sceneOrder.indexOf(scene);$('sceneCount').textContent=String(position+1).padStart(2,'0')+' / '+sceneOrder.length;$('progress').style.width=((position+1)/sceneOrder.length*100)+'%';$('prevButton').disabled=position===0;$('nextButton').disabled=position===sceneOrder.length-1;document.querySelectorAll('#dots button').forEach((b,i)=>{b.classList.toggle('active',sceneOrder[i]===scene);b.setAttribute('aria-current',String(sceneOrder[i]===scene));});deck.dataset.scene=scene;copy.classList.remove('changing');syncMotion();clearInterval(recordTimer);if(scene===4)selectStep(0);if(scene===5){published=false;$('publishButton').disabled=false;$('publishButton').textContent='공유 화면 확인하기';$('publishStatus').textContent='영상과 제목이 다른 사람에게 이렇게 보입니다.';}document.dispatchEvent(new CustomEvent('presentation:scene',{detail:{scene}}));}
function go(n){n=Math.max(0,Math.min(scenes.length-1,n));if(n===scene)return;if(![10,11].includes(n))stageReturn=null;scene=n;clearTimeout(timer);clearTimeout(transitionTimer);clearTimeout(animationTimer);copy.classList.add('changing');try{history.replaceState(null,'','#'+scene);}catch{}transitionTimer=setTimeout(render,reduced.matches?0:160);schedule();}
function selectStep(index){
  document.querySelectorAll('.step').forEach((b,i)=>{b.classList.toggle('selected',i===index);b.setAttribute('aria-pressed',String(i===index));});
  video.pause();video.currentTime=[0,3,8][index];
  $('mediaTag').textContent=['팬 준비하기 · 영상 00:00','마늘 넣기 · 영상 00:03','마늘 볶기 · 영상 00:08'][index];
}
function publish(){
  setAuto(false);
  if(published){nextScene();return;}
  published=true;$('publishStatus').textContent='요리 기록을 공유할 화면을 확인했습니다.';
  $('publishButton').textContent='다음: 참여 보상 화면 보기';
}
sceneOrder.forEach((i,position)=>{const s=scenes[i];let b=document.createElement('button');b.setAttribute('aria-label',`${position+1}. ${s.name}`);b.onclick=()=>{setAuto(false);go(i);};$('dots').append(b);let tile=document.createElement('button');tile.innerHTML=`<span>${String(position+1).padStart(2,'0')}</span>${s.name}`;tile.onclick=()=>{$('overview').close();if([10,11].includes(i))openStage(i);else go(i);};$('sceneList').append(tile);});
document.querySelector('.wordmark').onclick=e=>{e.preventDefault();setAuto(false);go(0);};
$('sceneAction').onclick=nextScene;$('nextButton').onclick=nextScene;$('prevButton').onclick=previousScene;$('videoStageButton').onclick=()=>openStage(10);$('liveStageButton').onclick=()=>openStage(11);$('autoButton').onclick=()=>setAuto(!playing);$('motionButton').onclick=()=>{paused=!paused;syncMotion();};$('notesButton').onclick=()=>{const open=$('notes').hidden;$('notes').hidden=!open;$('notesButton').setAttribute('aria-pressed',String(open));};$('overviewButton').onclick=()=>{setAuto(false);$('overview').showModal();};$('closeOverview').onclick=()=>$('overview').close();$('fullscreenButton').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen?.();else deck.requestFullscreen?.().catch(()=>{});};$('publishButton').onclick=publish;$('reviewContinue').onclick=nextScene;$('characterContinue').onclick=nextScene;document.querySelectorAll('.step').forEach(b=>b.onclick=()=>selectStep(Number(b.dataset.step)));
document.addEventListener('keydown',e=>{if($('overview').open||e.altKey||e.ctrlKey||e.metaKey||e.target.closest('input,textarea,select,video,[contenteditable=true]'))return;if(e.target.matches('button,a,input,textarea,select')&&(e.key===' '||e.key==='Enter'))return;const k=e.key.toLowerCase();if(['arrowright','arrowleft',' ','pagedown','pageup','home','end','n','a','f'].includes(k))e.preventDefault();if(k==='arrowright'||k==='pagedown'||k===' ')nextScene();if(k==='arrowleft'||k==='pageup')previousScene();if(k==='home')go(0);if(k==='end')go(9);if(k==='n')$('notesButton').click();if(k==='a')setAuto(!playing);if(k==='f')$('fullscreenButton').click();});
document.addEventListener('visibilitychange',()=>{if(document.hidden){video.pause();clearTimeout(timer);}else{syncMotion();schedule();}});
window.presentation={go,next:nextScene,previous:previousScene,openStage,leaveStage:nextScene,getStageExitLabel:stageExitLabel,getScene:()=>scene};
const initial=Number(location.hash.slice(1));if(Number.isInteger(initial)&&initial>=0&&initial<scenes.length)scene=initial;render();requestAnimationFrame(()=>requestAnimationFrame(()=>deck.classList.remove('initializing')));
