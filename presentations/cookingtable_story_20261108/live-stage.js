'use strict';
(() => {
  const get = id => document.getElementById(id);
  const screening = get('screening'), workspace = get('liveWorkspace');
  const screeningVideo = get('screeningVideo'), liveVideo = get('liveVideo'), ninjaFrame = get('ninjaFrame');
  const existingClip = 'assets/fc06_20-30.mp4';
  const hidden = (el, value) => { el.hidden = value; };
  let screeningUrl = null, liveUrl = null, capture = null, sourceKind = null;
  let screeningTimer = null, liveTimer = null, messageTimer = null, previousScene = null;

  function message(text) {
    get('liveMessage').textContent = text; hidden(get('liveMessage'), false);
    clearTimeout(messageTimer); messageTimer = setTimeout(() => hidden(get('liveMessage'), true), 6500);
  }
  function showTools(stage) {
    stage.classList.add('tools-visible');
    if (stage === screening) {
      clearTimeout(screeningTimer);
      screeningTimer = setTimeout(() => { if (!screening.contains(document.activeElement)) screening.classList.remove('tools-visible'); }, 1800);
    } else {
      clearTimeout(liveTimer);
      liveTimer = setTimeout(() => { if (!get('liveSettings').hidden || workspace.contains(document.activeElement) && document.activeElement.tagName !== 'VIDEO') return; workspace.classList.remove('tools-visible'); }, 2200);
    }
  }
  function updateScreeningPlay() { get('screeningPlay').textContent = screeningVideo.paused ? '영상 재생' : '일시정지'; }
  function play(video) { return video.play().catch(() => { if (video === screeningVideo) showTools(screening); }); }
  function stopSource(reset = true) {
    if (capture) { const stream = capture; capture = null; stream.getTracks().forEach(track => track.stop()); }
    liveVideo.pause(); liveVideo.srcObject = null; liveVideo.removeAttribute('src'); liveVideo.load();
    ninjaFrame.removeAttribute('src'); hidden(ninjaFrame, true); hidden(liveVideo, true);
    if (liveUrl) { URL.revokeObjectURL(liveUrl); liveUrl = null; }
    if (reset) {
      sourceKind = null; workspace.classList.remove('has-source'); hidden(get('liveEmpty'), false); hidden(get('liveDisconnect'), true);
      get('liveSourceLabel').textContent = '요리 영상을 준비하세요'; get('liveState').textContent = '준비'; get('liveStatus').textContent = '저장 영상 또는 실시간 주방을 볼 수 있습니다';
    }
  }
  function sourceReady(kind, title, status) {
    clearTimeout(messageTimer); hidden(get('liveMessage'), true);
    sourceKind = kind; workspace.classList.add('has-source'); hidden(get('liveEmpty'), true); hidden(get('liveDisconnect'), false);
    get('liveSourceLabel').textContent = title; get('liveState').textContent = kind === 'file' ? '저장 영상' : kind === 'capture' ? '화면 공유' : '수신창'; get('liveStatus').textContent = status;
    hidden(get('liveSettings'), true); showTools(workspace);
  }
  function setLiveFile(file) {
    if (!file || !file.type.startsWith('video/')) { message('재생할 영상 파일을 선택해 주세요.'); return; }
    stopSource(false); liveUrl = URL.createObjectURL(file); liveVideo.src = liveUrl; liveVideo.muted = false; liveVideo.controls = true; hidden(liveVideo, false);
    sourceReady('file', file.name, '이 PC에서 선택한 영상을 재생합니다'); play(liveVideo);
  }
  function setScreeningFile(file) {
    if (!file || !file.type.startsWith('video/')) return;
    if (screeningUrl) URL.revokeObjectURL(screeningUrl);
    screeningUrl = URL.createObjectURL(file); screeningVideo.src = screeningUrl;
    get('screeningSource').textContent = file.name; screeningVideo.load(); play(screeningVideo); showTools(screening);
  }
  function setExistingClip() {
    stopSource(false); liveVideo.src = existingClip; liveVideo.muted = true; liveVideo.controls = true; hidden(liveVideo, false);
    sourceReady('file', '조리 영상 재생', '앱에 넣을 영상을 크게 확인하는 단계'); play(liveVideo);
  }
  function normalizeNinja(raw) {
    let u;
    try { u = new URL(raw); } catch { throw new Error('VDO.Ninja의 view 수신 링크를 넣어 주세요.'); }
    if (u.protocol !== 'https:' || !['vdo.ninja', 'www.vdo.ninja'].includes(u.hostname) || u.username || u.password || !u.searchParams.get('view')) {
      throw new Error('https://vdo.ninja/?view=… 형식의 수신 링크가 필요합니다.');
    }
    // 수신에 필요한 값만 복사한다. 송출·원격 스크립트 옵션은 가져오지 않는다.
    const safe = new URL('https://vdo.ninja/');
    for (const key of ['view', 'room', 'password', 'audience']) if (u.searchParams.has(key)) safe.searchParams.set(key, u.searchParams.get(key));
    safe.searchParams.set('cleanoutput', ''); return safe.href;
  }
  function connectNinja() {
    try {
      const url = normalizeNinja(get('ninjaUrl').value.trim()); stopSource(false); ninjaFrame.src = url; hidden(ninjaFrame, false);
      sourceReady('ninja', '주방 수신 화면', 'VDO.Ninja의 영상 수신 링크를 열었습니다');
    } catch (error) { message(error.message); }
  }
  async function shareApp() {
    if (!navigator.mediaDevices?.getDisplayMedia) { message('이 브라우저에서는 화면 공유를 열 수 없습니다. Chrome의 로컬 미리보기 또는 HTTPS에서 실행해 주세요.'); return; }
    try {
      // 사용자가 브라우저 선택 창에서 실제 앱 탭·창을 직접 고른다.
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      if (window.presentation.getScene() !== 11) { stream.getTracks().forEach(track => track.stop()); return; }
      stopSource(false); capture = stream; liveVideo.srcObject = stream; liveVideo.muted = true; liveVideo.controls = false; hidden(liveVideo, false);
      sourceReady('capture', '공유한 탭·창', '브라우저에서 고른 화면을 표시합니다'); play(liveVideo);
      const track = stream.getVideoTracks()[0];
      if (track) track.addEventListener('ended', () => { if (capture === stream) { stopSource(); message('화면 공유가 종료됐습니다.'); } }, { once: true });
    } catch (error) {
      if (error.name === 'NotAllowedError' || error.name === 'AbortError') message('화면 공유를 시작하지 않았습니다. 현재 입력은 유지합니다.');
      else message('화면 공유를 열지 못했습니다. 실제 앱은 별도 탭에서 계속 사용할 수 있습니다.');
    }
  }
  function settings(open) { hidden(get('liveSettings'), !open); if (open) { showTools(workspace); get('ninjaUrl').focus(); } }
  function syncScene(scene) {
    const videoOnly = scene === 10, live = scene === 11;
    get('screeningExit').textContent = window.presentation.getStageExitLabel(); get('liveExit').textContent = window.presentation.getStageExitLabel();
    screening.inert = !videoOnly; screening.setAttribute('aria-hidden', String(!videoOnly));
    workspace.inert = !live; workspace.setAttribute('aria-hidden', String(!live));
    if (videoOnly) { screening.classList.remove('tools-visible'); play(screeningVideo); } else screeningVideo.pause();
    if (!live && previousScene === 11) { stopSource(); settings(false); }
    if (live) { showTools(workspace); }
    previousScene = scene;
  }
  get('screeningPlay').onclick = () => { if (screeningVideo.paused) play(screeningVideo); else screeningVideo.pause(); showTools(screening); };
  screeningVideo.addEventListener('play', updateScreeningPlay); screeningVideo.addEventListener('pause', updateScreeningPlay);
  get('screeningSound').onclick = () => { screeningVideo.muted = !screeningVideo.muted; get('screeningSound').textContent = screeningVideo.muted ? '소리 켜기' : '소리 끄기'; get('screeningSound').setAttribute('aria-pressed', String(!screeningVideo.muted)); showTools(screening); };
  get('screeningFileButton').onclick = () => get('screeningFile').click(); get('screeningFile').onchange = e => { const file=e.target.files[0]; if(file)setScreeningFile(file); e.target.value=''; };
  get('screeningExit').onclick = () => window.presentation.leaveStage(); get('liveExit').onclick = () => window.presentation.leaveStage();
  get('chooseNinja').onclick = () => settings(true); get('chooseFile').onclick = () => get('liveFile').click(); get('chooseApp').onclick = shareApp;
  get('liveLocalButton').onclick = () => get('liveFile').click(); get('liveFile').onchange = e => { const file=e.target.files[0]; if(file)setLiveFile(file); e.target.value=''; };
  get('liveShareButton').onclick = shareApp; get('liveSettingsButton').onclick = () => settings(get('liveSettings').hidden); get('closeLiveSettings').onclick = () => settings(false);
  get('connectNinja').onclick = connectNinja; get('ninjaUrl').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); connectNinja(); } });
  get('loadExistingClip').onclick = setExistingClip; get('liveDisconnect').onclick = () => stopSource();
  liveVideo.addEventListener('error', () => { if (sourceKind === 'file') message('이 파일을 브라우저에서 재생하지 못했습니다. MP4/H.264 파일로 다시 선택해 주세요.'); });
  screeningVideo.addEventListener('error', () => { get('screeningSource').textContent = '영상을 재생하지 못했습니다 · 다른 영상 선택'; showTools(screening); });
  for (const stage of [screening, workspace]) { stage.addEventListener('pointermove', () => showTools(stage)); stage.addEventListener('focusin', () => showTools(stage)); }
  document.addEventListener('keydown', e => {
    if (get('overview').open || e.altKey || e.ctrlKey || e.metaKey || e.target.closest('input,textarea,select,[contenteditable=true]')) return;
    const scene = window.presentation.getScene();
    if (e.key.toLowerCase() === 'v') { window.presentation.openStage(10); return; }
    if (e.key.toLowerCase() === 'l') { window.presentation.openStage(11); return; }
    if (e.key.toLowerCase() === 'h' && (scene === 10 || scene === 11)) { e.preventDefault(); const stage = scene === 10 ? screening : workspace; if(stage.contains(document.activeElement)) document.activeElement.blur(); stage.classList.toggle('tools-visible'); }
    if (e.key === 'Escape' && scene === 11) settings(false);
  });
  document.addEventListener('presentation:scene', e => syncScene(e.detail.scene));
  document.addEventListener('visibilitychange', () => { if (document.hidden) { screeningVideo.pause(); if (sourceKind === 'file') liveVideo.pause(); } else if (window.presentation.getScene() === 10) play(screeningVideo); });
  window.addEventListener('pagehide', () => { stopSource(); if (screeningUrl) URL.revokeObjectURL(screeningUrl); });
  syncScene(window.presentation.getScene());
})();
