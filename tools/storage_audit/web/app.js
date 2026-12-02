'use strict';
(() => {
  let data, prefix = '', grouping = 'folder', category = null, page = 0;
  let liveTracking = location.protocol !== 'file:', polling = false, reportVersion = null;
  const selected = new Set();
  const PAGE_SIZE = 30;
  const $ = id => document.getElementById(id);
  const number = value => new Intl.NumberFormat('ko-KR').format(value);
  function bytes(value) {
    if (value == null) return '미측정';
    if (value === 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    const index = Math.min(4, Math.floor(Math.log(Math.max(1, value)) / Math.log(1000)));
    return `${(value / 1000 ** index).toLocaleString('en-US', {maximumFractionDigits: index >= 3 ? 2 : 1})} ${units[index]}`;
  }
  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text != null) element.textContent = text;
    return element;
  }
  function download(name, value, type = 'application/json') {
    const blob = new Blob([typeof value === 'string' ? value : JSON.stringify(value, null, 2)], {type});
    const url = URL.createObjectURL(blob), link = node('a');
    link.href = url; link.download = name; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function card(label, value, detail, color) {
    const element = node('div', 'metric');
    const title = node('div', 'metric-label');
    const dot = node('i', 'metric-dot'); dot.style.setProperty('--accent', color);
    title.append(dot, document.createTextNode(label));
    element.append(title, node('div', 'metric-value', value), node('div', 'metric-detail', detail));
    return element;
  }
  const categoryOf = f => data.categories[f.category] || data.categories.other;
  const total = rows => rows.reduce((sum, row) => sum + row.bytes, 0);
  const uniqueTotal = rows => [...new Map(rows.map(f => [f.oid, f.bytes])).values()].reduce((a, b) => a + b, 0);
  function ruleMatch(file, id) {
    return id === 'trash' ? file.path.split('/').includes('TRASH') : file.category === id;
  }
  function scopeRows() {
    return data.files.filter(f => (!prefix || f.path.startsWith(prefix)) && (!category || f.category === category));
  }
  function mapRows() {
    if ($('sizeMode').value === 'tracked') return scopeRows().filter(f => f.bytes > 0);
    return scopeRows().filter(f => f.working_bytes > 0).map(f => ({...f, bytes: f.working_bytes}));
  }
  function drawMetrics() {
    const summary = data.summary;
    $('metrics').replaceChildren(
      card('이 PC의 LFS 작업 파일', bytes(summary.working_bytes), `${number(summary.states.hydrated || 0)}개 다운로드 · ${number(summary.states.missing || 0)}개 없음`, '#c6b68c'),
      card('중복을 제외한 LFS 객체', bytes(summary.unique_bytes), `${number(summary.unique_objects)}개 SHA256 · 현재 체크아웃`, '#ac9bd7'),
      card('이 PC의 LFS 객체 캐시', bytes(data.cache.bytes), `${number(data.cache.objects)}개 객체 · 작업 폴더와 별도`, '#8db69f'),
      card('이 드라이브의 여유 공간', bytes(data.disk.free), `전체 ${bytes(data.disk.total)} · 저장소 밖 공간 포함`, '#b5c3cb'));
    const date = new Date(data.updated_at || data.generated_at);
    $('scanMeta').textContent = `${data.repository} · ${data.branch} · ${date.toLocaleString('ko-KR')} ${data.live_update ? '변경 반영' : '스냅샷'}${data.tracked_changes_present ? ' · 추적 파일 변경 있음' : ''}`;
    $('footerCommit').textContent = `snapshot / ${data.commit.slice(0, 8)}`;
    $('fileCount').textContent = `${number(summary.files)} FILES MAPPED · GB = 10⁹ BYTES`;
  }
  function grouped(rows, currentPrefix) {
    const map = new Map();
    for (const file of rows) {
      const rest = file.path.slice(currentPrefix.length), parts = rest.split('/');
      const key = currentPrefix + parts[0] + (parts.length > 1 ? '/' : '');
      if (!map.has(key)) map.set(key, {key, name: parts[0], files: [], bytes: 0, folder: parts.length > 1});
      const group = map.get(key); group.files.push(file); group.bytes += file.bytes;
    }
    return [...map.values()].sort((a, b) => b.bytes - a.bytes);
  }
  // Balanced binary treemap: every rectangle retains its exact share of area.
  function layout(items, x, y, w, h) {
    if (!items.length || w <= 0 || h <= 0) return [];
    if (items.length === 1) return [{...items[0], x, y, w, h}];
    const sum = total(items);
    let left = 0, split = 1, best = Infinity;
    for (let i = 1; i < items.length; i++) {
      left += items[i - 1].bytes;
      const distance = Math.abs(sum / 2 - left);
      if (distance < best) {best = distance; split = i;}
    }
    const first = items.slice(0, split), fraction = total(first) / sum;
    return w >= h
      ? [...layout(first, x, y, w * fraction, h), ...layout(items.slice(split), x + w * fraction, y, w * (1 - fraction), h)]
      : [...layout(first, x, y, w, h * fraction), ...layout(items.slice(split), x, y + h * fraction, w, h * (1 - fraction))];
  }
  function dominant(group) {
    const sums = {};
    group.files.forEach(f => sums[f.category] = (sums[f.category] || 0) + f.bytes);
    return data.categories[Object.keys(sums).sort((a, b) => sums[b] - sums[a])[0]] || data.categories.other;
  }
  function tile(rect, container) {
    if (rect.w < 4 || rect.h < 4) return;
    const button = node('button', `tile${rect.w < 140 || rect.h < 100 ? ' small' : ''}${rect.w < 75 || rect.h < 43 ? ' tiny' : ''}`);
    button.style.cssText = `left:${rect.x}px;top:${rect.y}px;width:${rect.w}px;height:${rect.h}px`;
    const color = dominant(rect).color;
    button.style.setProperty('--tile-color', color);
    button.title = `${rect.name}\n${bytes(rect.bytes)} · ${number(rect.files.length)}개 파일`;
    button.setAttribute('aria-label', button.title.replace('\n', ', '));
    const inside = node('span', 'tile-inner');
    inside.append(node('span', 'tile-label', rect.name), node('span', 'tile-size', bytes(rect.bytes)),
      node('span', 'tile-count', `${number(rect.files.length)} files${rect.folder ? ' · 폴더 열기 ↗' : ''}`));
    button.append(inside);
    button.addEventListener('click', () => {
      if (grouping === 'category') {category = rect.key; prefix = '';}
      else if (rect.folder) {prefix = rect.key;}
      else {$('search').value = rect.name;}
      page = 0; drawExplorer(); drawFiles();
    });
    container.append(button);
  }
  function drawMap() {
    const map = $('treemap'), rows = mapRows();
    map.replaceChildren();
    const w = map.clientWidth, h = map.clientHeight;
    if (!rows.length) {map.append(node('div', 'empty', '이 범위에 표시할 LFS 파일이 없습니다.')); return;}
    let groups;
    if (grouping === 'category') {
      groups = Object.keys(data.categories).map(key => ({key, name: data.categories[key].name,
        files: rows.filter(f => f.category === key)})).filter(g => g.files.length);
      groups.forEach(g => g.bytes = total(g.files)); groups.sort((a, b) => b.bytes - a.bytes);
    } else {groups = grouped(rows, prefix);}
    for (const rect of layout(groups, 0, 0, w, h)) {
      // At repository root, show nested folder groups, like a disk usage map.
      if (grouping === 'folder' && !prefix && rect.folder && rect.w > 180 && rect.h > 100) {
        const frame = node('div', 'tree-group');
        frame.style.cssText = `position:absolute;left:${rect.x + 3}px;top:${rect.y + 3}px;width:${rect.w - 6}px;height:${rect.h - 6}px;border-radius:6px;background:${dominant(rect).color}50;border:1px solid #00000012;overflow:hidden`;
        const heading = node('button', 'group-label');
        heading.style.cssText = 'display:flex;justify-content:space-between;gap:5px;width:100%;border:0;background:transparent;padding:6px 8px;font-size:10px;color:#6f6759;text-align:left;height:27px';
        heading.append(node('strong', '', rect.name), node('span', '', bytes(rect.bytes)));
        heading.addEventListener('click', () => {prefix = rect.key; page = 0; drawExplorer(); drawFiles();});
        frame.append(heading);
        const children = grouped(rect.files, rect.key);
        const bounds = layout(children, 0, 27, rect.w - 8, rect.h - 35);
        bounds.forEach(child => tile(child, frame)); map.append(frame);
      } else {tile(rect, map);}
    }
  }
  function drawExplorer() {
    const crumbs = $('breadcrumbs'); crumbs.replaceChildren();
    const root = node('button', '', '⌂ Repository');
    root.addEventListener('click', () => {prefix = ''; category = null; page = 0; drawExplorer(); drawFiles();}); crumbs.append(root);
    if (category) crumbs.append(node('span', '', ' / ' + data.categories[category].name));
    let current = '';
    for (const part of prefix.split('/').filter(Boolean)) {
      current += part + '/'; const target = current;
      const button = node('button', '', part);
      button.addEventListener('click', () => {prefix = target; page = 0; drawExplorer(); drawFiles();});
      crumbs.append(node('span', '', ' / '), button);
    }
    $('mapTotal').textContent = `${bytes(total(mapRows()))} mapped`;
    $('legend').replaceChildren(...Object.entries(data.categories).filter(([key]) => data.files.some(f => f.category === key)).map(([, info]) => {
      const label = node('span'), swatch = node('i'); swatch.style.background = info.color; label.append(swatch, info.name); return label;
    }));
    drawMap();
  }
  function drawRecommendations() {
    const container = $('recommendations');
    container.replaceChildren(node('div', 'rec-heading', 'REVIEW BEFORE CHANGING'));
    for (const rec of data.recommendations) {
      const label = node('label', 'rec'), input = node('input'); input.type = 'checkbox'; input.checked = selected.has(rec.id);
      input.setAttribute('aria-label', rec.title);
      input.addEventListener('change', () => {input.checked ? selected.add(rec.id) : selected.delete(rec.id); drawSelection();});
      const main = node('div', 'rec-main'), title = node('div', 'rec-title');
      const matches = data.files.filter(f => ruleMatch(f, rec.id));
      const local = matches.reduce((sum, f) => sum + f.working_bytes, 0);
      title.append(node('span', '', rec.title), node('span', '', bytes(local)));
      main.append(title, node('p', '', rec.description), node('span', 'rec-tag', `${rec.destination} · LFS 참조 ${bytes(rec.bytes)} / ${number(rec.count)}개`));
      label.append(input, main); container.append(label);
    }
    drawSelection();
  }
  function drawSelection() {
    const files = data.files.filter(f => [...selected].some(id => ruleMatch(f, id)));
    $('selectedBytes').textContent = bytes(files.reduce((sum, f) => sum + f.working_bytes, 0));
    $('selectedCount').textContent = files.length ? `${number(files.length)}개 경로 · 중복 선택 제외` : '선택한 항목 없음';
    $('exportPlan').disabled = !files.length;
  }
  function filtered() {
    const search = $('search').value.toLowerCase(), state = $('stateFilter').value;
    const duplicateOids = new Set(data.duplicates.map(g => g.oid));
    return scopeRows().filter(f => (!search || f.path.toLowerCase().includes(search) || f.oid.includes(search)) &&
      (state === 'all' || (state === 'duplicate' ? duplicateOids.has(f.oid) : f.state === state))).sort((a, b) => b.bytes - a.bytes);
  }
  function drawFiles() {
    const rows = filtered(), pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE)); page = Math.min(page, pages - 1);
    const labels = {hydrated: '다운로드 완료', pointer: '포인터', missing: '파일 없음', 'size-mismatch': '크기 불일치', unreadable: '읽기 실패', symlink: '심볼릭 링크', 'outside-root': '경로 확인 필요'};
    $('fileRows').replaceChildren(...rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map(f => {
      const tr = node('tr'), pathCell = node('td');
      pathCell.append(node('div', 'filename', f.path.split('/').at(-1)), node('div', 'filepath', f.path)); pathCell.title = 'SHA256: ' + f.oid;
      const typeCell = node('td'), type = node('span', 'type'), swatch = node('i'); swatch.style.background = categoryOf(f).color;
      type.append(swatch, categoryOf(f).name); typeCell.append(type);
      const stateCell = node('td'); stateCell.append(node('span', `state${f.state !== 'hydrated' ? ' issue' : ''}`, labels[f.state] || f.state));
      tr.append(pathCell, typeCell, stateCell, node('td', 'number', bytes(f.working_bytes)), node('td', 'number', bytes(f.bytes))); return tr;
    }));
    if (!rows.length) {const tr = node('tr'), td = node('td', 'empty', '조건에 맞는 파일이 없습니다.'); td.colSpan = 5; tr.append(td); $('fileRows').append(tr);}
    $('tableCount').textContent = `${number(rows.length)}개 · 로컬 ${bytes(rows.reduce((sum, f) => sum + f.working_bytes, 0))}`;
    $('pageInfo').textContent = `${number(rows.length ? page * PAGE_SIZE + 1 : 0)}–${number(Math.min(rows.length, (page + 1) * PAGE_SIZE))} / ${number(rows.length)}개`;
    $('previousPage').disabled = page === 0; $('nextPage').disabled = page >= pages - 1;
  }
  function drawCache() {
    const cache = data.cache;
    $('cacheCards').replaceChildren(
      card('실제 내려받은 작업 파일', bytes(data.summary.hydrated_bytes), `${number(data.summary.states.hydrated || 0)}개 · 포인터 제외`, '#c6b68c'),
      card('현재 체크아웃 객체 캐시', bytes(cache.current_bytes), '작업 파일과 별도인 캐시 사본', '#a798d3'),
      card('현재 체크아웃 밖의 캐시', bytes(cache.outside_current_bytes), `${number(cache.outside_current_objects)}개 · 삭제 가능 여부 미확인`, '#b2cabc'));
    $('historyInfo').textContent = data.history.scanned
      ? `로컬에 알려진 전체 refs: ${number(data.history.unique_objects)}개 고유 객체, ${bytes(data.history.unique_bytes)}. 현재 체크아웃 밖의 refs 객체는 ${bytes(data.history.outside_current_bytes)}입니다. 원격 과금 용량·reflog 전용 객체·다른 PC의 보유량은 포함하지 않습니다.`
      : '전체 refs 스캔을 생략한 스냅샷입니다. 과거 이력의 용량은 미측정입니다.';
    if (cache.errors.length || cache.size_mismatch_objects) $('historyInfo').append(document.createTextNode(` 캐시 읽기 오류 ${cache.errors.length}건 · 크기 불일치 ${cache.size_mismatch_objects}개. 집계 범위를 확인하세요.`));
    if (data.history.stale) $('historyInfo').append(document.createTextNode(' Git 변경 이후 전체 refs 수치는 이전 전체 스캔 시점의 값입니다. 실시간 갱신은 과거 이력을 다시 스캔하지 않습니다.'));
    $('duplicateList').replaceChildren(...data.duplicates.slice(0, 15).map(group => {
      const details = node('details', 'duplicate'); details.append(node('summary', '', `${group.paths.length}개 경로 · 추가 논리 크기 ${bytes(group.extra_logical_bytes)} · ${group.oid.slice(0, 12)}`));
      group.paths.forEach(path => details.append(node('code', '', path))); return details;
    }));
    if (!data.duplicates.length) $('duplicateList').append(node('p', '', '현재 경로에 동일 OID의 중복 참조가 없습니다.'));
    else $('duplicateList').append(node('p', '', `전체 ${number(data.duplicates.length)}개 중 상위 15개 그룹 표시 · 추가 경로 합계 ${bytes(data.summary.duplicate_path_bytes)}`));
  }
  function drawDeploy() {
    const rows = [
      {name: '원본·파생 영상', categories: ['video'], destination: '미디어 저장소 / 영구 볼륨', note: '영상 OID를 키로 보관하고 필요한 원본만 읽습니다. 서비스 이미지에 포함하지 않습니다.'},
      {name: '연구 자료·실험 특징', categories: ['research', 'features'], destination: '연구 보관소', note: '재현용 근거와 체크섬을 보존합니다. 앱 시작에 필요하지 않은 연구 자료는 분리합니다.'},
      {name: '분석 프레임', categories: ['frames'], destination: '작업별 캐시', note: '요청·응답과 원본 연결을 보존하고 재생성 가능성 검증 후 보존 주기를 정합니다.'},
      {name: 'DB 백업', categories: ['backup'], destination: '백업 저장소', note: '이 수치는 Git에 있는 백업 파일뿐입니다. 실행 중인 PostgreSQL 볼륨의 크기는 별도로 측정합니다.'},
      {name: '배포본·이미지·기타', categories: ['release', 'images', 'other'], destination: '릴리스 / 용도별 분리', note: 'Windows 실행 파일은 데스크톱 릴리스로 배포합니다. 서버에 필요한 정적 자산만 선별합니다.'},
      {name: '라벨·프로젝트·관측 기록', categories: [], destination: '일반 Git / PostgreSQL', note: `Git에 추적된 영상별 labels*.csv ${number(data.summary.label_csv_files)}개. AI 초안과 사람 검수·합의본의 구분, 원본 OID와 이력을 유지합니다.`},
    ];
    $('deployGroups').replaceChildren(...rows.map(row => {
      const element = node('article', 'panel deploy-card'), files = data.files.filter(f => row.categories.includes(f.category));
      element.append(node('h3', '', row.name), node('div', 'big', row.categories.length ? bytes(uniqueTotal(files)) : '일반 Git'), node('p', '', row.note), node('span', 'tag', row.destination));
      return element;
    }));
  }
  function drawAssets() {
    const assets = data.assets_analysis;
    $('assetGroups').replaceChildren(); $('assetExtensions').replaceChildren();
    if (!assets?.available) {
      $('assetNote').textContent = '이 보고서에는 ZIP 내부 분석이 없습니다. 에셋 분석을 포함한 보고서를 생성하거나 호스트 변경 감시를 시작하세요.';
      $('assetMetrics').replaceChildren(); return;
    }
    const archives = Object.values(assets.archives), available = archives.filter(a => a.state === 'available');
    $('assetMetrics').replaceChildren(
      card('현재 ZIP 파일', bytes(assets.zip_bytes), `${available.length}개 열람 가능 / ${archives.length}개 등록`, '#ac9bd7'),
      card('고유 보관 파일', number(assets.unique_entries), '중복 경로를 제외한 보관 객체', '#91b5a1'),
      card('원래 경로 참조', number(assets.mapped_paths), 'asset_index에 기록된 전체 참조', '#c6b68c'));
    const stored = available.length > 0 && available.every(a => a.stored_only);
    $('assetNote').textContent = `${stored ? 'ZIP_STORED 방식으로 압축 없이 묶은 보관 파일입니다. ' : ''}${assets.note}${available.length < archives.length ? ` 현재 ZIP ${archives.length - available.length}개는 없거나 읽을 수 없습니다.` : ''}`;
    assets.groups.slice(0, 15).forEach(group => {
      const row = node('div', 'asset-row'), label = node('div', 'asset-label');
      label.append(node('strong', '', group.name), node('span', '', `${bytes(group.bytes)} · ${number(group.count)}개`));
      const bar = node('div', 'asset-bar'), fill = node('i'); fill.style.width = `${assets.payload_bytes ? group.bytes / assets.payload_bytes * 100 : 0}%`; bar.append(fill);
      row.append(label, bar); $('assetGroups').append(row);
    });
    assets.extensions.forEach(row => $('assetExtensions').append(node('span', '', `${row.name} · ${number(row.count)}개 · ${bytes(row.bytes)}`)));
  }
  function validate(candidate) {
    if (!candidate || candidate.schema_version !== 1 || !Array.isArray(candidate.files) || candidate.files.length > 500000 || !candidate.summary || !candidate.cache || !candidate.categories || !candidate.disk || !candidate.history || !Array.isArray(candidate.duplicates) || !Array.isArray(candidate.recommendations)) throw Error('지원하지 않는 스캔 파일입니다. scan.py로 생성한 data.json을 선택하세요.');
    if (candidate.files.some(f => typeof f.path !== 'string' || !Number.isFinite(f.bytes) || f.bytes < 0 || typeof f.oid !== 'string' || !candidate.categories[f.category])) throw Error('파일 목록의 형식이 올바르지 않습니다.');
    return candidate;
  }
  function load(candidate, preserve = false) {
    data = validate(candidate);
    if (!preserve) {
      prefix = ''; category = null; page = 0; selected.clear();
      $('search').value = ''; $('stateFilter').value = 'all';
    }
    $('loadError').hidden = true;
    drawMetrics(); drawRecommendations(); drawExplorer(); drawFiles(); drawCache(); drawDeploy(); drawAssets();
  }
  document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => {
    document.querySelectorAll('[data-view]').forEach(b => b.classList.toggle('active', b === button));
    for (const view of ['map', 'assets', 'cache', 'deploy']) $('view-' + view).hidden = view !== button.dataset.view;
    if (button.dataset.view === 'map' && data) drawMap();
  }));
  document.querySelectorAll('[data-group]').forEach(button => button.addEventListener('click', () => {
    grouping = button.dataset.group; prefix = ''; category = null; page = 0;
    document.querySelectorAll('[data-group]').forEach(b => b.classList.toggle('active', b === button));
    if (data) {drawExplorer(); drawFiles();}
  }));
  $('search').addEventListener('input', () => {page = 0; if (data) drawFiles();});
  $('stateFilter').addEventListener('change', () => {page = 0; if (data) drawFiles();});
  $('sizeMode').addEventListener('change', () => {
    $('sizeModeNote').textContent = $('sizeMode').value === 'local' ? '삭제한 파일은 로컬 지도에서 빠집니다.' : '로컬 파일을 지워도 Git 참조는 남을 수 있습니다.';
    if (data) drawExplorer();
  });
  $('previousPage').addEventListener('click', () => {page--; drawFiles();});
  $('nextPage').addEventListener('click', () => {page++; drawFiles();});
  $('exportInventory').addEventListener('click', () => {
    if (!data) return;
    const files = filtered();
    download('robotable-lfs-inventory.json', {schema_version: 1, type: 'filtered-inventory',
      source_commit: data.commit, source_generated_at: data.generated_at,
      filters: {prefix, category, search: $('search').value, state: $('stateFilter').value},
      count: files.length, logical_bytes: total(files), unique_bytes: uniqueTotal(files),
      working_bytes: files.reduce((sum, f) => sum + f.working_bytes, 0), files});
  });
  $('exportPlan').addEventListener('click', () => {
    const files = data.files.filter(f => [...selected].some(id => ruleMatch(f, id)));
    download('robotable-storage-review-plan.json', {schema_version: 1, type: 'review-plan', source_commit: data.commit,
      source_generated_at: data.generated_at, created_at: new Date().toISOString(), actions_executed: false,
      selected_rules: [...selected], logical_bytes: total(files), unique_bytes: uniqueTotal(files),
      working_bytes: files.reduce((sum, f) => sum + f.working_bytes, 0),
      note: '검토 계획입니다. 삭제·이동·백업·배포를 실행하지 않았습니다. 후보 중복 선택은 경로 기준으로 제거했습니다.',
      files: files.map(f => ({path: f.path, oid: f.oid, bytes: f.bytes, category: f.category}))});
  });
  $('importButton').addEventListener('click', () => $('importFile').click());
  $('importFile').addEventListener('change', async event => {
    try {const file = event.target.files[0]; if (!file) return; if (file.size > 200000000) throw Error('스캔 파일은 200MB 이하로 선택하세요.'); load(JSON.parse(await file.text())); liveTracking = false; $('liveStatus').textContent = '가져온 스냅샷';}
    catch (error) {$('loadError').hidden = false; $('loadError').textContent = error.message;}
    event.target.value = '';
  });
  new ResizeObserver(() => {if (data && !$('view-map').hidden) drawMap();}).observe($('treemap'));
  async function refreshLive(force = false) {
    if (location.protocol === 'file:') { $('liveStatus').textContent = '파일 보기 · 스냅샷'; return; }
    if ((!liveTracking && !force) || polling) return;
    polling = true;
    try {
      const response = await fetch('api/status', {cache: 'no-store'});
      if (!response.ok) throw Error('status unavailable');
      const status = await response.json();
      $('liveStatus').textContent = status.watcher.active ? '● 변경 감지 중' : status.watcher.state === 'error' ? '변경 감시 오류' : '스냅샷 · 감시 중지';
      if (status.version && (force || status.version !== reportVersion)) {
        const snapshot = await fetch('data.json', {cache: 'no-store'});
        if (!snapshot.ok) throw Error('report unavailable');
        load(await snapshot.json(), true); reportVersion = status.version;
      }
      if (force) liveTracking = true;
    } catch (error) { $('liveStatus').textContent = '자동 갱신 연결 끊김'; }
    finally { polling = false; }
  }
  $('refreshButton').addEventListener('click', () => refreshLive(true));
  setInterval(() => {if (!document.hidden) refreshLive();}, 3000);
  document.addEventListener('visibilitychange', () => {if (!document.hidden) refreshLive();});
  try {load(window.STORAGE_AUDIT);}
  catch (error) {$('loadError').hidden = false; $('loadError').textContent = '스캔 데이터가 없습니다. scan.py를 실행하거나 생성된 data.json을 열어주세요.';}
  refreshLive();
})();
