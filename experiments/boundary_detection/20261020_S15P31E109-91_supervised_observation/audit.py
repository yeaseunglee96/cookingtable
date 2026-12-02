"""Freeze existing review flags and provenance without changing source labels."""
import csv
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def csv_rows(path):
    return list(csv.DictReader(Path(path).open(encoding='utf-8-sig')))


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main(args):
    out = HERE / 'runs' / args.run
    if (out / 'cohort.json').exists():
        raise RuntimeError('Run already exists; preserve the previous audit')
    manifest = csv_rows(ROOT / 'Dataset/manifest.csv')
    catalog = csv_rows(ROOT / 'video/manifest.csv')
    by_oid = {r['oid'].split(':')[-1]: r for r in catalog}
    candidates = [(ROOT / r['review_path'], r) for r in manifest]
    candidates += [(p, None) for p in sorted((ROOT / 'video').rglob('labels_*.json'))]
    records = []
    for p, official in candidates:
        d = json.loads(p.read_text(encoding='utf-8-sig'))
        for video in d.get('videos', []):
            oid = video.get('sha256', '').removeprefix('sha256:')
            if oid not in by_oid:
                raise ValueError(f'Unknown video OID: {p}')
            row = by_oid[oid]
            annotation = video.get('annotation', {})
            segments = annotation.get('segments', [])
            reviewed = [s for s in segments if s.get('reviewed') is True]
            provenance = d.get('provenance', {})
            label_path = p.with_suffix('.csv')
            csv_segments = csv_rows(label_path)
            assert len(csv_segments) == len(segments), p
            for a, b in zip(csv_segments, segments):
                # Desktop CSV export rounds to milliseconds; JSON retains full precision.
                assert abs(float(a['start_s']) - float(b['start_s'])) <= .000501, p
                assert abs(float(a['end_s']) - float(b['end_s'])) <= .000501, p
                assert a['label'] == b['label'], p
            duration = float(row['duration_s'])
            for s in segments:
                assert 0 <= float(s['start_s']) < float(s['end_s']) <= duration + .05, p
            if official:
                assert sha(p) == official['review_sha256']
                assert sha(label_path) == official['annotation_sha256']
            archival = 'luna-recipe-review' in p.parts
            checked = bool(reviewed)
            group_old_unreviewed = sum(s.get('grouping_provenance', {}).get('human_reviewed') is False for s in reviewed)
            record = dict(oid=oid, id=oid[:12], title=Path(row['path']).stem,
                          video_path=row['path'], duration_s=duration, csv_path=label_path.relative_to(ROOT).as_posix(),
                          review_path=p.relative_to(ROOT).as_posix(), csv_sha256=sha(label_path), review_sha256=sha(p),
                          author=annotation.get('author', ''), completed=annotation.get('completed'),
                          segment_count=len(segments), checked_count=len(reviewed), unchecked_count=len(segments)-len(reviewed),
                          annotator_type=provenance.get('annotator_type'), top_human_reviewed=provenance.get('human_reviewed'),
                          historical_group_human_false_count=group_old_unreviewed,
                          archival=archival, in_dataset=official is not None,
                          included=checked and not archival,
                          reason='historical same-author source revision; use current export' if archival else
                                 ('no segment has reviewed=true' if not checked else 'only explicitly reviewed segments'),
                          reviewed_segments=[dict(start_s=float(s['start_s']), end_s=float(s['end_s']), label=s['label']) for s in reviewed])
            records.append(record)
    # Conservatively bind clips/reencodes and common source URLs before splitting.
    parents = {}
    def find(x):
        parents.setdefault(x, x)
        if parents[x] != x:
            parents[x] = find(parents[x])
        return parents[x]
    def union(a, b):
        a, b = find(a), find(b)
        parents[max(a,b)] = min(a,b)
    for row in catalog + manifest:
        oid = row['oid'].split(':')[-1]
        find(oid)
        for key in ['parent_oid', 'source_url', 'source_group']:
            value = row.get(key)
            if value:
                union(oid, value.split(':')[-1] if key == 'parent_oid' else key+':'+value)
    videos = {}
    for ref in records:
        if not ref['included']:
            continue
        oid = ref['oid']
        if oid not in videos:
            row = by_oid[oid]
            obj = ROOT / '.git/lfs/objects' / oid[:2] / oid[2:4] / oid
            videos[oid] = dict(oid=oid, id=oid[:12], path=row['path'], duration_s=float(row['duration_s']),
                               source_group=find(oid), cache_path=obj.relative_to(ROOT).as_posix(),
                               cached=obj.exists() and obj.stat().st_size==int(row['file_size']),
                               file_size=int(row['file_size']), references=[])
        videos[oid]['references'].append(ref)
    total = dict(unique_videos=len(videos), references=sum(len(v['references']) for v in videos.values()),
                 checked_segments=sum(r['checked_count'] for r in records if r['included']),
                 source_groups=len({v['source_group'] for v in videos.values()}),
                 cached_videos=sum(v['cached'] for v in videos.values()),
                 missing_bytes=sum(v['file_size'] for v in videos.values() if not v['cached']),
                 unchecked_records=sum(r['checked_count']==0 for r in records),
                 history_conflict_records=sum(r['historical_group_human_false_count']>0 for r in records if not r['archival']))
    result = dict(jira='S15P31E109-91', head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  script_sha256=sha(__file__), source_manifest_sha256=sha(ROOT/'video/manifest.csv'),
                  dataset_manifest_sha256=sha(ROOT/'Dataset/manifest.csv'), summary=total,
                  inclusion='Current references: only individual segments with reviewed exactly true. No source flags are edited. Completed/top-level/AI history do not create review approval. Historical same-author exports excluded as superseded revisions.',
                  csv_json_time_policy='CSV milliseconds agree within 0.000501s. Preserve JSON full precision and require exact label text/order/count.',
                  multiple_authors='Keep each reference separate, same video/source fold. No synthesized consensus.',
                  records=records, videos=sorted(videos.values(),key=lambda v:v['oid']))
    dump(out/'cohort.json',result)
    # A standalone desktop request, not a repository source-label modification.
    desktop = Path.home() / 'Desktop'
    desktop.mkdir(exist_ok=True)
    target = desktop / '라벨_검수_확인목록_20261020.md'
    def link(relative):
        return '['+Path(relative).name+']('+ (ROOT/relative).as_uri()+')'
    text = ['# 라벨 검수 확인 목록', '', '작성일: 2026-10-20 · Jira: [S15P31E109-91](https://ssafy.atlassian.net/browse/S15P31E109-91)', '',
            '이 목록은 **새로운 사람 검수를 완료했다는 기록이 아닙니다.** 현재 JSON의 구간별 `reviewed` 체크와 처리 이력을 읽어 확인할 대상을 정리했습니다. 원본 CSV·JSON은 변경하지 않았습니다.', '',
            '## 적용 기준', '',
            '- 학습에는 구간별 `reviewed: true`인 라벨만 사용합니다. 작성자 이름, 완료 표시, 대화 답변만으로 검수 상태를 올리지 않습니다.',
            '- 아래 2번 자료는 현재 검수 체크가 있으므로 모두 포함하며 추가 검수는 필수가 아닙니다. 과거 AI 묶음 이력의 `human_reviewed: false`는 별도 이력으로 보존하며 현재 체크를 임의로 취소하지 않습니다.',
            '- 같은 영상의 다른 작성자 라벨은 별도로 보존합니다. 같은 작성자의 과거 내보내기는 현재본과 중복 학습하지 않습니다.', '',
            '## 1. 검수 체크가 없는 파일과 현재 영상 포함 상태', '']
    included_oids=set(videos)
    excluded_video_oids={r['oid'] for r in records if not r['archival'] and not r['checked_count']}-included_oids
    text.insert(4,f'**현재 검수 체크가 있는 {len(videos)}편을 모두 사용합니다. 미검수 때문에 제외되는 영상은 {len(excluded_video_oids)}편입니다. 새 청경채 검수본도 실제 체크를 확인해 포함했습니다. 이전 미검수 파일은 과거 이력으로 보존합니다.**')
    unchecked = [r for r in records if not r['archival'] and r['checked_count']<r['segment_count']]
    for r in unchecked:
        text += [f'### {r["title"]}', '', f'- 영상 OID: `{r["oid"]}`', f'- 작성자: {r["author"] or "미입력"}',
                 f'- 사람 검수 체크: **{r["checked_count"]}/{r["segment_count"]}구간** · 완료 표시: `{r["completed"]}`',
                 f'- 이 파일 처리: {"미체크 구간 제외" if not r["checked_count"] else "체크된 구간만 포함"}',
                 ('- 영상 처리: 같은 영상의 최신 검수 체크 완료 파일이 있어 영상은 포함합니다. 아래 새 참조를 사용합니다.' if r['oid'] in included_oids else '- 영상 처리: 체크된 참조가 없으므로 제외합니다. 실제 구간 검수 후 다시 포함할 수 있습니다.'),
                 f'- 영상: {link(r["video_path"])}',f'- 라벨: {link(r["csv_path"])} · 검수 상태: {link(r["review_path"])}', '']
        for current in records:
            if current['included'] and current['oid']==r['oid']:
                text += [f'- 현재 포함 참조: {current["author"] or "작성자 미입력"}, **{current["checked_count"]}/{current["segment_count"]}구간 체크** · {link(current["review_path"])}','']
    if not unchecked:
        text += ['현재 확인한 개인 라벨 내보내기에서 미체크 구간을 발견하지 못했습니다.', '']
    conflicts = [r for r in records if not r['archival'] and r['historical_group_human_false_count']]
    text += ['## 2. 참고용 이력: 모두 학습에 포함하는 검수 체크 완료 자료', '',
             f'**{len(conflicts)}개 라벨 파일 / {len({r["oid"] for r in conflicts})}개 영상. 현재 구간별 사람 검수 체크가 있으므로 모두 사용합니다. 추가 검수는 필수가 아닙니다.** 과거 AI 묶음 이력과 현재 체크를 구분하기 위한 참고 목록입니다.', '',
             '| 영상 / OID 앞 12자리 | 작성자 | 검수 체크 | 과거 묶음의 미검수 기록 | 영상·라벨·JSON |',
             '|---|---|---:|---:|---|']
    for r in conflicts:
        text.append(f'| {r["title"]} / `{r["id"]}` | {r["author"] or "미입력"} | {r["checked_count"]}/{r["segment_count"]} | {r["historical_group_human_false_count"]} | {link(r["video_path"])} / {link(r["csv_path"])} / {link(r["review_path"])} |')
    text += ['', '## 3. 과거 버전·다른 작성자 중복 확인', '']
    for r in records:
        if r['archival']:
            current=[q for q in records if not q['archival'] and q['oid']==r['oid'] and q['author']==r['author']]
            text += [f'- `{r["id"]}` {r["title"]}: 과거 {r["segment_count"]}구간 체크본({link(r["review_path"])})은 보존하고 현재 '+', '.join(str(q['segment_count'])+'구간 체크본('+link(q['review_path'])+')' for q in current)+'을 사용합니다. 과거본을 새 독립 작성자 라벨로 합치지 않습니다.']
    for v in videos.values():
        if len(v['references'])>1:
            text += [f'- `{v["id"]}` 동일 영상에 '+', '.join(r['author']+' '+str(r['segment_count'])+'구간 ('+link(r['review_path'])+')' for r in v['references'])+'이 있습니다. 각 작성자 참조를 분리하고 같은 학습/평가 폴드에 둡니다.']
    text += ['', '## 감사 결과', '',
             f'- 현재 포함 대상: {total["unique_videos"]}개 영상, {total["references"]}개 개인 참조, 체크된 {total["checked_segments"]}구간.',
             f'- 출처·부모 영상 관계를 묶은 원본 그룹: {total["source_groups"]}개. 통계는 이 감사 시점의 파일 기준입니다.',
             '- 체크 확인은 형식·상태 감사입니다. 제가 해당 영상 전부를 재생해 새로 사람이 검수했다는 뜻이 아닙니다.',
             '- 로컬 링크는 이 PC 전용입니다. 일부 영상은 Git LFS 포인터 상태라 원본 다운로드 후 재생해야 합니다.',
             f'- 기계 판독 가능한 전체 목록: {link((out/"cohort.json").relative_to(ROOT).as_posix())}', '']
    target.write_text('\n'.join(text),encoding='utf-8-sig')
    dump(out/'desktop_artifact.json',dict(path=str(target),sha256=sha(target)))
    print(json.dumps(dict(summary=total,desktop_path=str(target)),ensure_ascii=True))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--run',default='20261020_cohort_audit_v1')
    main(parser.parse_args())
