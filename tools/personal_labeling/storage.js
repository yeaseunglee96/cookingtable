'use strict';

// A separate database and workspace prefix keep the shared 1080p tool untouched.
const personal = {
  workspace: new URLSearchParams(location.search).get('workspace')?.trim() || '내 작업',
  db: null, records: new Map(), urls: new Map(),
  async open() {
    this.db = await new Promise((resolve, reject) => {
      const req = indexedDB.open('robotable-personal-labeling-v1', 1);
      req.onupgradeneeded = () => {
        req.result.createObjectStore('videos', {keyPath: 'id'}).createIndex('workspace', 'workspace');
        req.result.createObjectStore('labels', {keyPath: 'video_id'});
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
      req.onblocked = () => reject(new Error('다른 개인 라벨링 창을 닫고 다시 열어 주세요.'));
    });
    this.db.onversionchange = () => this.db.close();
    await this.load();
  },
  async load() {
    const tx = this.db.transaction('videos');
    const req = tx.objectStore('videos').index('workspace').getAll(this.workspace);
    const rows = await new Promise((resolve, reject) => {
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    this.records = new Map(rows.map(r => [r.id, r]));
  },
  async identify(file) {
    // Streaming through the loopback Python service avoids loading a large
    // video into one JavaScript ArrayBuffer. No file is saved by this endpoint.
    const response = await fetch('/api/hash', {method: 'POST', body: file,
      headers: {'Content-Type': 'application/octet-stream'}});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '영상 SHA256 계산에 실패했습니다. 실행기를 다시 켜 주세요.');
    return result;
  },
  async add(file, fps) {
    const url = URL.createObjectURL(file);
    let metadata;
    try {
      metadata = await new Promise((resolve, reject) => {
        const v = document.createElement('video');
        const timeout = setTimeout(() => done(new Error('영상 정보를 읽지 못했습니다. H.264 MP4를 권장합니다.')), 20000);
        const done = error => {
          clearTimeout(timeout); v.onloadedmetadata = null; v.onerror = null;
          v.removeAttribute('src'); v.load();
          if (error) reject(error); else resolve(metadata);
        };
        v.onloadedmetadata = () => {
          if (!Number.isFinite(v.duration) || v.duration <= 0 || !v.videoWidth || !v.videoHeight) {
            done(new Error('영상 길이 또는 해상도가 올바르지 않습니다.')); return;
          }
          metadata = {duration_s: v.duration, width: v.videoWidth, height: v.videoHeight}; done();
        };
        v.onerror = () => done(new Error('지원하지 않거나 손상된 영상입니다: ' + file.name));
        v.preload = 'metadata'; v.src = url;
      });
    } finally { URL.revokeObjectURL(url); }
    const identity = await this.identify(file);
    const id = crypto.randomUUID();
    const record = {id, workspace: this.workspace, file,
      meta: {id, asset_id: id, display_title: file.name, filename: file.name,
        file_size: file.size, last_modified: file.lastModified, ...metadata,
        sha256: identity.sha256, registered_video_id: identity.registered?.id || null,
        lfs_path: identity.registered?.lfs_path || null,
        nominal_fps: identity.registered?.fps || fps, fps_source: identity.registered ? 'registry' : 'user-entered', full_recording: true, source_offset_s: 0}};
    await new Promise((resolve, reject) => {
      const tx = this.db.transaction('videos', 'readwrite');
      tx.objectStore('videos').add(record);
      tx.oncomplete = resolve; tx.onabort = () => reject(tx.error || new Error('영상 저장 공간이 부족합니다.'));
    });
    this.records.set(id, record);
    return record.meta;
  },
  async ensureIdentities() {
    // Upgrade existing browser records in place, keeping video IDs and labels.
    for (const record of this.records.values()) {
      const identity = await this.identify(record.file);
      if (record.meta.sha256 && record.meta.sha256 !== identity.sha256) throw new Error('영상 해시가 기존 기록과 다릅니다: ' + record.meta.filename);
      Object.assign(record.meta, {sha256: identity.sha256,
        registered_video_id: identity.registered?.id || null, lfs_path: identity.registered?.lfs_path || null});
      if (identity.registered) Object.assign(record.meta, {nominal_fps: identity.registered.fps, fps_source: 'registry'});
      await new Promise((resolve, reject) => {
        const tx = this.db.transaction('videos', 'readwrite'); tx.objectStore('videos').put(record);
        tx.oncomplete = resolve; tx.onabort = () => reject(tx.error);
      });
    }
  },
  videoUrl(id) {
    // Only the playing video keeps an object URL alive.
    for (const [key, url] of this.urls) if (key !== id) {URL.revokeObjectURL(url); this.urls.delete(key);}
    if (!this.urls.has(id)) this.urls.set(id, URL.createObjectURL(this.records.get(id).file));
    return this.urls.get(id);
  },
  async request(path, options) {
    if (!this.db) throw new Error('개인 저장소가 열리지 않았습니다.');
    if (path === '/api/health') return {connected: true};
    if (path === '/api/manifest') return {dataset: this.workspace, collection_id: 'personal-v1', videos: [...this.records.values()].map(r => r.meta)};
    const id = path.startsWith('/api/labels/') ? decodeURIComponent(path.slice('/api/labels/'.length)) : null;
    if (id && !this.records.has(id)) throw new Error('현재 작업공간의 영상이 아닙니다.');
    if (options?.method === 'POST') {
      const data = JSON.parse(options.body);
      validate(data.segments, this.records.get(id).meta);
      return new Promise((resolve, reject) => {
        const tx = this.db.transaction('labels', 'readwrite');
        const store = tx.objectStore('labels');
        let saved, conflict = false;
        const req = store.get(id);
        req.onsuccess = () => {
          const revision = req.result?.revision || 0;
          if (revision !== data.base_revision) {conflict = true; tx.abort(); return;}
          saved = {video_id: id, revision: revision + 1, author: data.author,
            completed: data.completed, segments: data.segments, saved_at: new Date().toISOString()};
          store.put(saved);
        };
        tx.oncomplete = () => resolve(saved);
        tx.onabort = () => {
          const e = new Error(conflict ? '다른 창에서 저장했습니다. JSON 백업 후 저장본을 불러와 주세요.' : '저장 공간을 확인해 주세요. JSON으로 백업할 수 있습니다.');
          if (conflict) e.status = 409;
          reject(e);
        };
      });
    }
    const req = this.db.transaction('labels').objectStore('labels')[id ? 'get' : 'getAll'](id || undefined);
    return new Promise((resolve, reject) => {
      req.onsuccess = () => resolve(id ? req.result || blank(id) : Object.fromEntries(req.result.filter(r => this.records.has(r.video_id)).map(r => [r.video_id, r])));
      req.onerror = () => reject(req.error);
    });
  }
};
