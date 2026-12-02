"""Refresh a descriptive report from verified outputs, never manufacture scores."""
import json
from pathlib import Path
import summarize20
import pilot20 as p
import run as base


if __name__=='__main__':
    summarize20.main()
    s=base.read(p.ROOT/'summary.json')
    report=p.HERE/'report/pilot20.md';text=report.read_text('utf8')
    start=text.index('## 5. 결과');end=text.index('## 6.',start)
    result=f"## 5. 결과\n\n판독·구조 회수 완료: 원본{s['completed_originals']}/20개, 클립{s['completed_clips']}/35개, 고유 이미지{s['unique_images']}/1747장, 회수 요청{s['completed_requests']}/76회입니다. 실제 이미지 도구 열람은 겹침 포함{s['actual_image_reads']}회입니다.\n\n"
    result+=f"완료 원본 중 허용 읽기 범위를 지킨 원본은{s['protocol_clean_completed_originals']}개입니다. 범위 이탈 출력이 있는 클립 {len(s['protocol_deviation_clips'])}개는 격리 표시하며 대체 참조로 승인하지 않습니다. 구조 회수 수와 프로토콜 적합 수는 구분합니다.\n\n"
    repairs=2 if (p.ROOT/'schema-repair-2.json').exists() else 1
    result+=f"위 요청 수는 수락된 출력 기준입니다. 거절된 출력 {len(s['rejected_requests'])}회와 그 이미지 재열람은 별도 보존하며 실제 열람 합계에는 포함합니다. 현재 총 요청 상한은 원래76회+형식 교정{repairs}회={76+repairs}회입니다.\n\n"
    result+='| 원본 OID 앞8자 | 보존 길이(초) | 표본 완료/계획 | 동작 회차 | 전환 후보 | 불확실·미관측 표본 | 반복 수 · 범위 | 상태 |\n|---|---:|---:|---:|---:|---:|---|---|\n'
    for o in s['originals']:
        state=('완료·범위이탈' if o['protocol_deviation_clips'] else '완료') if o['complete'] else '진행 전/중'
        result+=f"| {o['original_sha256'][:8]} | {o['duration_s']:.2f} | {o['observed_samples']}/{o['planned_samples']} | {o['occurrence_spans']} | {o['transition_candidates']} | {o['uncertain_or_not_visible_samples']} | 1회·보존{len(o['clip_oids'])}클립 | {state} |\n"
    result+='\n각 행은 서로 다른 원본이며 클립 개수로 원본 수를 늘리지 않습니다. 회차는 모델이 남긴 관찰 단위, 전환 후보는 인접 표본의 회차·동작·외형·가시성 변화입니다. 불확실성으로의 전환도 포함하므로 필요 경계 정답 수·FP·FN으로 해석하지 않습니다. 각 클립의 descriptive-summary.json에 원본 관찰·기존 라벨·해시·겹침 변경·충돌을 보존합니다.\n\n'
    conflicts=sum(o['cross_chunk_core_conflicts'] for o in s['originals'])
    overlaps=sum(o['overlap_disagreements'] for o in s['originals'])
    result+=f'겹침 변경 신고 {overlaps}건, core 기록 간 회차 충돌 {conflicts}건입니다. 모델의 신고와 구조 검사이며 독립 의미 일치율이 아닙니다.\n\n'
    text=text[:start]+result+text[end:]
    if s['status']=='complete':
        text=text.replace('입력 고정, 판독 진행 중','20원본 판독 회수 완료, 범위 적합 별도 집계·사람 의미 검수 전')
        text=text.replace('아직 판독 진행 중이며 결과를 미리 확정하지 않습니다.','20원본 판독을 회수했습니다. 입력 범위 이탈 출력은 별도로 격리하며, 사람 의미 검수와 전체AI100 확대 결정은 남아 있습니다.')
        text=text.replace('판독 전이므로 누락 사례를 만들지 않습니다.','독립 사람 검수 전이므로 누락률과 근거 없는 경계의 비율은 미측정입니다.')
    report.write_bytes(text.encode('utf8'))
    # A review inventory is a to-do list, never a human-review checkbox export.
    todo=[]
    for c in p.all_clips():
        path=p.clip_root(c)/'descriptive-summary.json'
        if not path.exists():continue
        v=base.read(path)
        todo.append({'original_sha256':c['original_sha256'],'clip_sha256':c['clip_sha256'],
          'source_media':c['media_absolute_path'],'old_labels':c['labels_path'],'old_project':c['project_path'],
          'new_observations':path.relative_to(p.REPO).as_posix(),
          'uncertain_samples':[o['sample_index'] for o in v['observations'] if o['visibility']!='observed'],
          'phase_change_brackets':v['transition_candidates'],
          'status':'pending_independent_human_review','no_existing_review_flags_changed':True})
    p.write(p.ROOT/'review-todo.json',{'purpose':'Human contrast of brief-event retention, unsupported boundaries and overlap conflicts; not an accuracy result','items':todo})
