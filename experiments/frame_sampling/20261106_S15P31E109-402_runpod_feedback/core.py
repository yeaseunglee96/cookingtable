"""관찰 근거·새 프레임·재시도 한도를 지키는 피드백 정책. 모델·API 호출 없음."""
import hashlib
import json
import math
import random

PRIORITY = {"high": 0, "medium": 1, "low": 2}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_issue(issue, seconds, evidence_ids):
    if not isinstance(issue, dict):
        return False
    a, b = issue.get('start'), issue.get('end')
    return (isinstance(a, (int, float)) and isinstance(b, (int, float))
            and math.isfinite(a) and math.isfinite(b) and 0 <= a < b <= seconds
            and issue.get('priority') in PRIORITY
            and bool(issue.get('evidence_ids'))
            and set(issue['evidence_ids']) <= set(evidence_ids))


def agree(first, second):
    """두 판정에서 같은 종류·겹치는 구간만 요청. 일치는 정확성 보증이 아니다."""
    out = []
    for a in first:
        for b in second:
            if a['kind'] == b['kind'] and max(a['start'], b['start']) < min(a['end'], b['end']):
                out.append(dict(a, start=max(a['start'], b['start']), end=min(a['end'], b['end'])))
                break
    return out


def plan(issues, available, seen, seconds, max_new=36, max_windows=3):
    """문제별 ±6초 대칭 창. 상위 요청에 고르게 배분하고 같은 프레임은 반복하지 않음."""
    options, skipped, used = [], [], set()
    for issue in sorted(issues, key=lambda x: (PRIORITY[x['priority']], x['start'])):
        center = (issue['start'] + issue['end']) / 2
        lo, hi = max(0, math.floor(center - 6)), min(seconds - 1, math.ceil(center + 6))
        ts = [t for t in sorted(available) if lo <= t <= hi and t not in seen]
        identity = (issue['kind'], lo, hi)
        if identity in used:
            skipped.append({'reason': 'duplicate_request', 'request': issue})
            continue
        used.add(identity)
        if not ts:
            skipped.append({'reason': 'no_new_observations', 'request': issue})
            continue
        if len(options) >= max_windows:
            skipped.append({'reason': 'window_limit', 'request': issue})
            continue
        options.append({'request': issue, 'range': [lo, hi], 'options': ts, 'times': []})
    selected = set()
    # 한 구간이 예산을 독점하지 않게 우선순위가 정해진 창들에 순환 배분.
    while len(selected) < max_new:
        changed = False
        for request in options:
            candidates = [t for t in request['options'] if t not in selected]
            if not candidates or len(selected) >= max_new:
                continue
            # 중앙에서 시작해 이미 배정된 관측과 거리를 벌린다.
            center = sum(request['range']) / 2
            t = (min(candidates, key=lambda t: (abs(t-center), t)) if not request['times']
                 else max(candidates, key=lambda t: (min(abs(t-s) for s in request['times']), -t)))
            selected.add(t); request['times'].append(t); changed = True
        if not changed:
            break
    for request in options:
        request.pop('options')
        request['times'].sort()
    return {'requests': options, 'times': sorted(selected), 'skipped': skipped,
            'budget': max_new, 'new_count': len(selected)}


def random_control(available, seen, count, seed):
    candidates = sorted(set(available) - set(seen))
    if len(candidates) < count:
        raise ValueError('Equal-budget control unavailable')
    return sorted(random.Random(seed).sample(candidates, count))


def matched_random_control(requests, available, seen, seed):
    """사진 수뿐 아니라 창 안 상대 시각도 같은 무작위 대조군을 만든다."""
    available=set(available); occupied=set(seen); selected=[]
    rng=random.Random(seed)
    for request in requests:
        ts=request['times']
        if not ts:continue
        offsets=[t-ts[0] for t in ts]
        anchors=sorted(available);rng.shuffle(anchors)
        for anchor in anchors:
            candidate={anchor+dt for dt in offsets}
            if candidate<=available and not candidate & occupied:
                selected.extend(candidate);occupied.update(candidate);break
        else:
            raise ValueError('Matched-window random control unavailable')
    return sorted(selected)


def merge(base, extra):
    """유효한 새 시점만 추가. 기존 라벨과 실패 원문은 덮어쓰지 않음."""
    out = {r['t']: dict(r) for r in base}
    for row in extra:
        if row.get('visibility') in {'observed', 'uncertain', 'not_visible'} and row['t'] not in out:
            out[row['t']] = dict(row)
    return [out[t] for t in sorted(out)]


def compact_observations(rows):
    """같은 관찰 필드의 연속 반복만 묶고 관측 시점은 모두 보존한다."""
    groups=[]
    for row in rows:
        key=tuple(str(row.get(k,'') or '') for k in ['verb','object','state','visibility'])
        if groups and groups[-1]['key']==key:
            groups[-1]['times'].append(row['t'])
        else:groups.append({'key':key,'times':[row['t']]})
    return groups


def budget_seconds(rate_per_hour, already_spent=10.757777072722092, cap=20, reserve=2, max_minutes=90):
    """디스크 여유를 포함한 단가로 시간 상한을 정하고 기존 지출도 집계한다."""
    if rate_per_hour <= 0:
        raise ValueError('Unknown rate')
    remaining = cap - reserve - already_spent
    return max(0, min(max_minutes * 60, int(remaining / rate_per_hour * 3600)))
