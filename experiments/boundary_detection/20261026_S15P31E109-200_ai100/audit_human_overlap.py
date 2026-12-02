"""Metadata-only cross-cohort identity audit; never reads human labels or AI test values."""
import csv,json,hashlib
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from datetime import datetime,timezone
H=Path(__file__).resolve().parent;R=H.parents[2]
def read(p):return json.loads(p.read_text('utf-8-sig'))
def youtube(s):
 if not s:return None
 if s.startswith('youtube:'):return s.split(':',1)[1]
 u=urlparse(s)
 if u.netloc.lower() in ('youtu.be','www.youtu.be'):return u.path.strip('/').split('/')[0]
 if u.netloc.lower() in ('www.youtube.com','youtube.com','m.youtube.com'):
  return parse_qs(u.query).get('v',[None])[0] or (u.path.split('/')[-1] if u.path.startswith(('/shorts/','/embed/')) else None)
 return None
with (R/'Dataset/manifest.csv').open(encoding='utf-8-sig',newline='') as f:human=list(csv.DictReader(f))
ai=read(H/'runs/allocation_v2/allocation.json');rows=[]
for h in human:
 ids={h[k].removeprefix('sha256:') for k in ('oid','parent_oid') if h[k]};vid=youtube(h['source_url'])
 match=[{'clip_sha256':x['clip_sha256'],'original_sha256':x['original_sha256'],'split':x['allocation'],'reasons':(['exact_oid_or_parent_oid'] if ids&{x['clip_sha256'],x['original_sha256']} else[])+(['same_youtube_video_id'] if vid and vid==youtube(x['source_key']) else[])} for x in ai if ids&{x['clip_sha256'],x['original_sha256']} or vid and vid==youtube(x['source_key'])]
 rows.append({'human_oid':h['oid'],'human_parent_oid':h['parent_oid'],'human_source_url':h['source_url'],'human_review_path':h['review_path'],'metadata_matches':match,'unmatched_identity_limit':'no exact match is not proof of independent capture, especially missing URL/parent identity'})
result={'at':datetime.now(timezone.utc).isoformat(),'jira':'S15P31E109-200','human_rows':len(rows),'human_rows_with_metadata_match':sum(bool(x['metadata_matches']) for x in rows),'matched_ai_clips':len({m['clip_sha256'] for x in rows for m in x['metadata_matches']}),'matched_ai_originals':len({m['original_sha256'] for x in rows for m in x['metadata_matches']}),'human_missing_source_url':sum(not h['source_url'] for h in human),'rows':rows,'scope':'Metadata only, no label reads, images, feature arrays or model scores; no independent holdout assertion. Human16-derived candidate has prior development exposure regardless of exact identity overlap.','human_manifest_sha256':hashlib.sha256((R/'Dataset/manifest.csv').read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(H/'human_cohort_overlap_addendum.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
