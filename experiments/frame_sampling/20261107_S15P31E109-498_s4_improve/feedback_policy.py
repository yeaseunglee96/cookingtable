"""관측 누락과 clip 밖 맥락 누락을 구분한다. 외부 호출·라벨 추가는 하지 않는다."""
def route_gap(*,in_s3,inside_clip,source_available,s4_retries=0,s3_rereads=0):
 if in_s3:
  if not inside_clip:raise ValueError('S3 support contradicts gap location')
  return 'retry_same_s4_once' if s4_retries<1 else 'retain_unresolved_summary_gap'
 if not inside_clip:
  return 'request_original_context' if source_available else 'unknown_outside_available_media'
 if not source_available:return 'unknown_missing_source'
 return 'request_bounded_s3_evidence' if s3_rereads<1 else 'retain_unresolved_visual_gap'

def to_original_time(clip_local_s,offset_s):
 if clip_local_s<0 or offset_s<0:raise ValueError('Negative time')
 return clip_local_s+offset_s
