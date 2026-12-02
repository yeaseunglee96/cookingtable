'use strict';
function emptyWorkspace() {
  $('title').textContent = '내 영상 추가로 시작하세요';
  $('overall').textContent = '0 / 0 완료';
  document.querySelector('.workbench').hidden = true;
  document.querySelector('.segments').hidden = true;
  $('author').disabled = true;
  $('export').disabled = true;
  $('import').disabled = true;
}
async function startPersonal() {
  $('workspaceName').value = personal.workspace;
  try { await personal.open(); await init(); }
  catch(e) {emptyWorkspace(); $('addVideos').disabled = true; notice('개인 저장소를 열지 못했습니다: ' + e.message);}
}
$('switchWorkspace').onclick = () => {
  const name = $('workspaceName').value.trim();
  if (!name || name.length > 80) {notice('작업공간 이름을 1–80자로 입력해 주세요.'); return;}
  if (name === personal.workspace) return;
  const url = new URL(location.href); url.searchParams.set('workspace', name);
  // beforeunload retains the unsaved-work confirmation from the editor.
  location.href = url.href;
};
$('addVideos').onclick = () => $('videoFiles').click();
let registeringVideos = false;
const isVideoFile = file => file.type?.startsWith('video/') || /\.(mp4|webm|mov|m4v|mkv|avi|ogv)$/i.test(file.name);
async function registerVideos(selected) {
  if (registeringVideos) {notice('영상을 등록 중입니다. 완료 후 다시 추가해 주세요.'); return;}
  if (!personal.db || !manifest) {notice('개인 저장소 준비가 끝난 뒤 영상을 추가해 주세요.'); return;}
  const allFiles = [...selected], files = allFiles.filter(isVideoFile);
  if (!files.length) {notice('영상 파일을 끌어놓거나 선택해 주세요. H.264 MP4를 권장합니다.'); return;}
  const fps = Number($('videoFps').value);
  if (!Number.isFinite(fps) || fps < 1 || fps > 240) {notice('실제 영상의 프레임률을 1–240 사이로 입력해 주세요.'); return;}
  registeringVideos = true;
  $('addVideos').disabled = true;
  let added = 0, firstAdded = null;
  const errors = allFiles.filter(file => !isVideoFile(file)).map(file => `${file.name}: 영상 파일이 아닙니다.`);
  try {
  for (const file of files) {
    try {
      notice(`${file.name} 등록 중…`);
      const v = await personal.add(file, fps);
      manifest.videos.push(v); states[v.id] = blank(v.id); added++;
      firstAdded ??= v.id;
    } catch(e) {errors.push(`${file.name}: ${e.message}`);}
  }
  if (manifest?.videos.length) {
    document.querySelector('.workbench').hidden = false;
    document.querySelector('.segments').hidden = false;
    for (const id of ['author', 'export', 'import']) $(id).disabled = false;
    if (firstAdded) selectVideo(firstAdded); else render();
    persist();
  }
  notice(`${added}개 영상 등록 완료. 프레임 이동은 입력한 ${fps} fps 기준입니다.${errors.length ? ' ' + errors.join(' / ') : ''}`);
  } finally {
    $('videoFiles').value = ''; $('addVideos').disabled = false; registeringVideos = false;
  }
}
$('videoFiles').onchange = () => registerVideos($('videoFiles').files);

let dragDepth = 0;
const hasDraggedFiles = event => Array.from(event.dataTransfer?.types || []).includes('Files');
function clearDropHint() {dragDepth = 0; document.documentElement.classList.remove('dragging-video');}
document.addEventListener('dragenter', event => {
  if (!hasDraggedFiles(event)) return;
  event.preventDefault(); dragDepth++;
  document.documentElement.classList.add('dragging-video');
});
document.addEventListener('dragover', event => {
  if (!hasDraggedFiles(event)) return;
  event.preventDefault(); event.dataTransfer.dropEffect = registeringVideos ? 'none' : 'copy';
});
document.addEventListener('dragleave', event => {
  if (dragDepth && --dragDepth <= 0) clearDropHint();
});
document.addEventListener('drop', event => {
  if (!hasDraggedFiles(event) && !dragDepth) return;
  event.preventDefault(); clearDropHint();
  return registerVideos(event.dataTransfer?.files || []);
});
window.addEventListener('blur', clearDropHint);

// JSON can move between PCs after the recipient reselects the original files.
// New exports match complete SHA256 hashes; old backups retain an explicit
// metadata-confirmation fallback and cannot be imported into PostgreSQL.
$('importFile').onchange = async () => {
  const file = $('importFile').files[0]; if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    if (data.tool !== 'robotable-personal-labeling' || data.schema_version !== 1 || !Array.isArray(data.videos)) throw new Error('개인 영상 화면에서 내보낸 JSON이 아닙니다.');
    const incoming = [], ids = new Set(), mapped = [];
    for (const item of data.videos) {
      let known = videoInfo(item.id);
      if (item.sha256 && known && known.sha256 !== item.sha256) throw new Error('영상 SHA256이 다릅니다: ' + item.filename);
      if (!known || known.asset_id !== item.asset_id) {
        const matches = item.sha256 ? manifest.videos.filter(v => v.sha256 === item.sha256)
          : manifest.videos.filter(v => v.filename === item.filename && v.file_size === item.file_size && v.width === item.width && v.height === item.height && Math.abs(v.duration_s - item.duration_s) < .001);
        if (matches.length !== 1) throw new Error(`${item.filename}: 원본 파일을 먼저 추가해 주세요. 같은 파일이 여러 개면 별도 작업공간을 사용하세요.`);
        known = matches[0]; if (!item.sha256) mapped.push(item.filename);
      }
      if (ids.has(known.id) || !item.annotation) throw new Error('중복 영상 또는 잘못된 라벨입니다.');
      if (inFlight.has(known.id) || states[known.id].conflict) throw new Error('저장 중이거나 충돌한 영상이 있습니다. 저장본을 확인한 뒤 다시 시도해 주세요.');
      validate(item.annotation.segments, known);
      if (typeof item.annotation.author !== 'string' || item.annotation.author.length > 100 || typeof item.annotation.completed !== 'boolean' || (item.annotation.completed && !item.annotation.segments.length)) throw new Error('작성자/완료 상태가 올바르지 않습니다.');
      ids.add(known.id); incoming.push({id: known.id, annotation: item.annotation});
    }
    if (!incoming.length) throw new Error('가져올 영상이 없습니다.');
    if (mapped.length && !confirm(`다른 작업공간의 영상입니다. 파일명·크기·길이가 같은 다음 파일이 동일한 원본인지 확인해 주세요:\n${mapped.join('\n')}\n라벨을 연결할까요?`)) return;
    if (incoming.some(v => states[v.id].segments.length || states[v.id].dirty) && !confirm('이 영상들의 현재 라벨을 JSON 내용으로 바꿀까요? 먼저 JSON 백업을 권장합니다.')) return;
    for (const item of incoming) {
      const s = states[item.id]; clearTimeout(timers[item.id]);
      Object.assign(s, {author: item.annotation.author, completed: item.annotation.completed,
        segments: item.annotation.segments, dirty: true, generation: s.generation + 1, message: 'JSON 불러옴 · 저장 대기'});
      queue(item.id);
    }
    resetDraft(); $('author').value = state().author; persist(); render();
    notice(`${incoming.length}개 영상의 라벨을 불러왔습니다.`);
  } catch(e) {notice('불러오기 실패: ' + e.message);}
  finally {$('importFile').value = '';}
};
$('export').onclick = async () => {
  if (registeringVideos) {notice('영상 등록이 끝난 뒤 내보내 주세요.'); return;}
  $('export').disabled = true;
  try {
    notice('전체 영상 SHA256과 등록 목록 확인 중…');
    await personal.ensureIdentities();
    for (const v of manifest.videos) Object.assign(v, personal.records.get(v.id).meta);
    render();
    const labeled = manifest.videos.filter(v => v.id === active && states[v.id].segments.length);
    if (labeled.some(v => !states[v.id].author.trim())) throw new Error('라벨을 입력한 영상마다 작성자 이름을 입력해 주세요.');
    exportJson();
    const unknown = labeled.filter(v => !v.registered_video_id).map(v => v.filename);
    notice(unknown.length ? `CSV를 내보냈습니다. 다음 영상은 관리자에게 원본 LFS 등록도 요청해 주세요: ${unknown.join(', ')}` : '현재 영상 CSV 제출 준비 완료. 해당 영상 폴더에 작성자별 CSV로 제출하세요.');
  } catch(e) {notice('내보내기 실패: ' + e.message);}
  finally {$('export').disabled = false;}
};
startPersonal();

// Install the CSV import after the personal JSON-backup handler.
const personalLegacyImport = $('importFile').onchange;
$('importFile').onchange = async () => {
 const file=$('importFile').files[0];if(!file)return;
 if(!file.name.toLowerCase().endsWith('.csv'))return personalLegacyImport();
 try {
  if(!active)throw new Error('원본 영상을 먼저 선택해 주세요.');
  if(inFlight.has(active)||state().conflict)throw new Error('저장 중이거나 충돌한 영상입니다.');
  const segments=LabelCsv.parse(await file.text()).map(s=>({...s,id:crypto.randomUUID(),notes:'',uncertain:false}));
  validate(segments,videoInfo(active));
  if(state().segments.length&&!confirm('현재 선택한 영상의 라벨을 CSV 내용으로 바꿀까요? 먼저 CSV로 백업해 주세요.'))return;
  state().segments=segments;markChanged();resetDraft(segments.at(-1)?.end_s??0);
  notice('현재 영상에 CSV 구간을 불러왔습니다. 저장 상태를 확인해 주세요.');
 }catch(error){notice('불러오기 실패: '+error.message);}
 finally{$('importFile').value='';}
};
