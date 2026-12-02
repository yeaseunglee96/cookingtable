'use strict';
(function (scope) {
  function quote(value) {
    const text = String(value ?? '');
    return /[",\r\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
  }
  function encode(segments) {
    return 'start_s,end_s,label\n' + segments.map(s =>
      [Number(s.start_s).toFixed(3), Number(s.end_s).toFixed(3), quote(s.label)].join(',')
    ).join('\n') + (segments.length ? '\n' : '');
  }
  function parse(text) {
    text = text.replace(/^\uFEFF/, '');
    const rows = []; let row = [], cell = '', quoted = false, closed = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (quoted) {
        if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
        else if (ch === '"') { quoted = false; closed = true; }
        else cell += ch;
      } else if (ch === '"') {
        if (cell || closed) throw new Error('CSV 따옴표 형식이 올바르지 않습니다.');
        quoted = true;
      } else if (ch === ',' || ch === '\n' || ch === '\r') {
        row.push(cell); cell = ''; closed = false;
        if (ch !== ',') {
          if (ch === '\r' && text[i + 1] === '\n') i++;
          if (row.some(v => v !== '')) rows.push(row);
          row = [];
        }
      } else {
        if (closed) throw new Error('CSV 따옴표 뒤에 잘못된 문자가 있습니다.');
        cell += ch;
      }
    }
    if (quoted) throw new Error('CSV 따옴표가 닫히지 않았습니다.');
    if (cell || row.length || closed) { row.push(cell); rows.push(row); }
    if (!rows.length || rows[0].join(',') !== 'start_s,end_s,label')
      throw new Error('CSV 헤더는 start_s,end_s,label이어야 합니다.');
    return rows.slice(1).map((values, index) => {
      if (values.length !== 3 || !values[0].trim() || !values[1].trim() ||
          !Number.isFinite(Number(values[0])) || !Number.isFinite(Number(values[1])))
        throw new Error('CSV ' + (index + 2) + '행의 컬럼 또는 시간이 올바르지 않습니다.');
      return {start_s: Number(values[0]), end_s: Number(values[1]), label: values[2]};
    });
  }
  function download(video, annotation) {
    const source = video.repo_path || video.filename || video.display_title || video.id;
    const stem = source.split('/').pop().replace(/\.[^.]+$/, '');
    const author = (annotation.author.trim() || '작성자미입력').replace(/[<>:"/\\|?*\s]/g, '_');
    const url = URL.createObjectURL(new Blob(['\uFEFF', encode(annotation.segments)], {type: 'text/csv;charset=utf-8'}));
    const link = document.createElement('a'); link.href = url;
    link.download = stem + '__labels_' + author + '.csv'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const api = {encode, parse, download};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  scope.LabelCsv = api;
})(typeof globalThis !== 'undefined' ? globalThis : window);
