"""출력 실패·이미지 부족을 구분하는 다음 회차의 명시적 관문. 모델 판단을 위조하지 않는다."""
import math


def temporal_support(start, end, evidence_times, duration):
    if type(start) not in [int,float] or type(end) not in [int,float] or not evidence_times:return False
    if not math.isfinite(start) or not math.isfinite(end):return False
    return 0<=start<end<=duration and min(evidence_times)<=start<end<=max(evidence_times)+1


def copied_prefix_at_cap(global_ids, candidate_ids, cap):
    """후보 전체 중 앞쪽 상한 개수만 복사했는지 표시. 단독으로 의미 오류를 확정하지 않음."""
    return len(global_ids)==cap and len(candidate_ids)>cap and global_ids==candidate_ids[:cap]


def next_route(format_ok, time_grounded, coverage_supported, prefix_saturated, missing_visual_evidence):
    if not format_ok:return 'S4_format_repair'
    if not time_grounded:return 'reject_ungrounded_audit'
    if not coverage_supported or prefix_saturated:return 'S4_regroup_or_train'
    if missing_visual_evidence:return 'S3_selective_reread'
    return 'retain_candidate_pending_independent_evaluation'
