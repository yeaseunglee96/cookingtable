"""Versioned annotation convention and read-only inter-annotator comparison."""
import json
import math
from pathlib import Path

POLICY_VERSION = 'recipe-stage-events-v1'
POLICY_TEXT = '''반복 동작은 단계로, 투입·조건 변화는 사건으로

1. 같은 재료·조리 조건에서 반복하는 볶기·젓기·뒤집기는 하나의 조리 단계로 묶습니다. 손이 멈추거나 도구를 바꾸었다는 이유만으로 나누지 않습니다.
2. 재료·액체·양념 투입, 덜어내기·옮기기는 짧아도 별도 사건입니다. 서로 다른 재료를 연속 투입하거나 같은 재료를 나중에 다시 넣으면 각각 보존합니다.
3. 실제 불 켜기·끄기·화력 조절, 뚜껑 열기·닫기, 조리 방식 전환은 별도 사건 또는 새 단계입니다. 손동작·표현 차이만으로 조건 변화라고 판단하지 않습니다.
4. 주변 닦기 등 동시 부수 행동과 상세 재료·도구·상태는 프레임별 관찰문에 남깁니다. 주 조리 단계가 유지되면 부수 행동 때문에 나누지 않습니다.
5. 최소 구간 길이로 짧은 사건을 삭제하지 않습니다. 투입은 실제 이동이 시작되는 프레임부터 끝나는 프레임까지, 조절은 조작 시작부터 끝까지 표시합니다. 경계는 [시작, 끝)입니다.
6. 한 장으로 전후 변화·재료를 확정하지 않습니다. 사람은 전후 영상을 재생해 경계를 조정합니다. 선택한 샘플 간격보다 짧은 사건은 놓칠 수 있습니다.
7. 두 사람이 같은 영상 하나를 독립 라벨링한 뒤 경계와 사건 종류를 합의합니다. 이 버전을 고정한 뒤 S1을 평가하며 점수에 맞춰 정답을 바꾸지 않습니다. 기준을 바꾸면 새 버전으로 다시 평가합니다.

예: 볶기 → 젓기 → 볶기는 한 단계. 쌀 투입 → 볶기 → 쌀 추가 투입은 세 구간입니다.
기존 검수본은 자동으로 축소하지 않습니다. 새 기준을 적용한 구간도 사람이 다시 확인해야 합니다.'''

# Keep the same convention in the model instruction and the review UI.
PROMPT_POLICY = '''Use recipe-stage-events-v1 granularity for label, keeping full detail in description:
- Keep ONE stable cooking-stage label for repeated frying, stirring, tossing or turning of the same contents under the same cooking conditions. A hand pause, utensil change or a stirring pose alone is NOT a new stage. Use a stage name such as "Cooking onions"; do not alternate Frying/Stirring/Sauteing synonyms for the same stage.
- Preserve ingredient, liquid and seasoning additions, removals and transfers as separate event labels, even if brief. Name a specific ingredient only when visible evidence supports it. Distinct visible additions (e.g. bacon then garlic) must have distinct labels; a later repeated addition must not be merged across an intervening stage.
- Preserve actual visible stove on/off or heat adjustment and lid opening/closing as events. Preserve a real change of cooking method as a new stage. Do not infer heat settings, transitions or simmering from the previous label, a hand pose, or absence of hands.
- If the same cooking stage remains visible, keep its label when a secondary action such as wiping the stove happens; record that secondary action fully in description. If the main cooking stage cannot be identified, describe the visible action without inventing continuity.
- Never discard an event because of short duration. When an addition/adjustment ends, return to the underlying cooking-stage label supported by the current frame; do not keep the previous event label just for consistency.
- The previous label is a wording reference, not evidence of unseen contents or a reason to suppress a newly visible event. A single frame cannot establish exact temporal boundaries. Human review determines the final boundaries.'''


def load_reference(file, sha, duration):
    """Read without changing either annotation. JSON proves video identity; CSV cannot."""
    from core import Document, validate
    file = Path(file)
    if file.suffix.lower() == '.csv':
        doc = Document(duration, 30, sha)
        doc.import_csv(file)
        rows, policy, identity = doc.segments, None, 'user_confirmed_csv'
    else:
        data = json.loads(file.read_text(encoding='utf-8-sig'))
        if data.get('format_version') == 1:
            video_sha, rows = data['sha256'], data['segments']
            policy = (data.get('annotation_source') or {}).get('annotation_policy')
        else:
            video = next((v for v in data.get('videos', []) if v.get('sha256') == sha), None)
            if not video: raise ValueError('같은 영상 SHA256의 라벨이 없습니다.')
            video_sha, rows = video['sha256'], video['annotation']['segments']
            policy = data.get('provenance', {}).get('annotation_policy')
        if video_sha != sha: raise ValueError('영상 SHA256이 다릅니다.')
        validate(rows, duration)
        identity = 'sha256_verified'
    # A comparison must not quietly treat a partial annotation as complete.
    if not rows or abs(rows[0]['start_s']) > .001 or abs(rows[-1]['end_s'] - duration) > .001:
        raise ValueError('비교 라벨이 영상 전체를 덮지 않습니다.')
    if any(abs(a['end_s'] - b['start_s']) > .001 for a, b in zip(rows, rows[1:])):
        raise ValueError('비교 라벨에 빈 구간이 있습니다.')
    return rows, policy, identity


def compare_boundaries(current, reference, tolerance):
    """Ordered one-to-one boundary matching. No S1 score or consensus is inferred."""
    if not math.isfinite(tolerance) or tolerance < 0: raise ValueError('허용 오차가 올바르지 않습니다.')
    if not current or not reference: raise ValueError('비교할 라벨 구간이 없습니다.')
    if abs(current[0]['start_s'] - reference[0]['start_s']) > .001 or abs(current[-1]['end_s'] - reference[-1]['end_s']) > .001:
        raise ValueError('두 라벨이 같은 영상 범위를 덮어야 합니다.')
    for rows in (current, reference):
        if any(abs(a['end_s'] - b['start_s']) > .001 for a, b in zip(rows, rows[1:])):
            raise ValueError('빈 구간을 정리한 뒤 경계를 비교하세요.')
    def edges(rows):
        return [dict(time_s=b['start_s'], before=a['label'], after=b['label'])
                for a, b in zip(rows, rows[1:])]
    left, right = edges(current), edges(reference)
    matches, only_left, only_right = [], [], []
    i = j = 0
    while i < len(left) and j < len(right):
        delta = left[i]['time_s'] - right[j]['time_s']
        if abs(delta) <= tolerance + 1e-9:
            matches.append(dict(current=left[i], reference=right[j], delta_s=delta,
                labels_equal=(left[i]['before'], left[i]['after']) == (right[j]['before'], right[j]['after'])))
            i += 1; j += 1
        elif delta < 0: only_left.append(left[i]); i += 1
        else: only_right.append(right[j]); j += 1
    return dict(tolerance_s=tolerance, matching='ordered_one_to_one', matches=matches,
                current_only=only_left + left[i:], reference_only=only_right + right[j:],
                status='comparison_only_not_consensus')
