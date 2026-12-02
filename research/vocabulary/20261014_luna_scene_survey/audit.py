"""Audit traceability and write the completed survey report without model calls."""
import csv, hashlib, json
from collections import Counter
from pathlib import Path
BASE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
rows=read(BASE/'inventory.json');coverage=[];usage=Counter();checks=[];excluded=[];versions=Counter();total_frames=0
for row in rows:
    folder=BASE/'videos'/row['oid'][:12]
    selection=read(folder/'selection.json');validation=read(folder/'validated.json');receipt=read(folder/'receipt.json')
    observation=read(folder/('observations.json' if (folder/'observations.json').exists() else 'result.json'))
    ids=[f['frame_id'] for f in selection['frames']]
    assert 0<len(ids)<=20 and len(ids)==len(set(ids))
    assert selection['oid']==row['oid'] and selection['video_id']==row['video_id']
    assert all(0<=f['time_s']<float(row['duration_s']) for f in selection['frames'])
    assert sha(folder/'sheet.jpg')==selection['sheet_sha256']
    assert receipt['valid'] and receipt['requested_model']=='gpt-6-luna' and not receipt['tool_calls']
    prompt=(folder/'prompt.txt').read_text(encoding='utf8')
    assert hashlib.sha256(('gpt-6-luna'+'medium'+prompt+selection['sheet_sha256']).encode()).hexdigest()==receipt['input_hash']
    assert [f['frame_id'] for f in observation['frames']]==ids
    assert validation['frame_count']==len(ids)
    codes={c['code'] for c in observation['candidates']}
    assert len(codes)==len(observation['candidates'])==validation['candidate_count']
    assert all(set(f['term_codes'])<=codes for f in observation['frames'])
    assert all(c['evidence_frame_ids'] and set(c['evidence_frame_ids'])<=set(ids) for c in observation['candidates'])
    total_frames+=len(ids);versions[receipt['prompt_version']]+=1;usage.update({k:v for k,v in receipt['usage'].items() if isinstance(v,(int,float))})
    excluded.extend({'video_id':row['video_id'],'code':c} for c in validation.get('excluded_unsupported_candidate_codes',[]))
    coverage.append(dict(video_id=row['video_id'],path=row['path'],oid=row['oid'],duration_s=row['duration_s'],sample_frames=len(ids),scan_frames=selection['scan_frames'],candidate_count=len(codes),prompt_version=receipt['prompt_version'],sheet='videos/'+row['oid'][:12]+'/sheet.jpg'))
raw=read(BASE/'raw_candidates.json');source_map={c['source_candidate_id']:c for c in raw};vocabulary=read(BASE/'vocabulary_candidates.json')
assert len(source_map)==len(raw)
for term in vocabulary['terms']:
    assert term['source_candidate_ids'] and set(term['source_candidate_ids'])<=source_map.keys()
    allowed={f for sid in term['source_candidate_ids'] for f in source_map[sid]['evidence_frame_ids']}
    assert term['evidence_frame_ids'] and set(term['evidence_frame_ids'])<=allowed
synthesis=read(BASE/'synthesis/receipt.json');assert synthesis['valid'] and not synthesis['tool_calls'] and synthesis['requested_model']=='gpt-6-luna'
usage.update({k:v for k,v in synthesis['usage'].items() if isinstance(v,(int,float))})
with (BASE/'video_coverage.csv').open('w',encoding='utf-8-sig',newline='') as stream:
    writer=csv.DictWriter(stream,fieldnames=list(coverage[0]));writer.writeheader();writer.writerows(coverage)
report=dict(passed=True,video_files=len(rows),selected_frames=total_frames,max_frames_per_video=max(c['sample_frames'] for c in coverage),raw_candidates=len(raw),merged_terms=len(vocabulary['terms']),prompt_versions=dict(versions),excluded_unsupported_candidates=excluded,requested_model='gpt-6-luna',usage_including_synthesis=dict(usage),human_reviewed=False)
(BASE/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
lines=['# 영상별 조사 범위','',f"총 {len(rows)}개 영상 파일, {total_frames}개 선택 장면. 파일마다 최대20장. 같은 원본의 클립·해상도 변형도 포함하므로 독립된 레시피 수를 뜻하지 않습니다.",'','| 영상ID | 파일 | 길이(초) | 표본 | 원시 후보 | 장면 모음 |','|---|---|---:|---:|---:|---|']
for c in coverage:
    name=Path(c['path']).name
    lines.append(f"| {c['video_id']} | {name} | {float(c['duration_s']):.2f} | {c['sample_frames']} | {c['candidate_count']} | [보기]({c['sheet']}) |")
(BASE/'COVERAGE.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
notes=['# 조사 결과와 사용 범위','',f"전체 {len(rows)}개 영상 파일에서 {total_frames}개 장면을 Luna(gpt-6-luna, medium)에 제공했습니다. 영상별 표본은 최대20개이며, 원시 후보 {len(raw)}개를 {len(vocabulary['terms'])}개 어휘 후보로 통합했습니다.",'','## 파일','- VOCABULARY.md: 단계별 어휘와 정의','- vocabulary_candidates.csv / .json: 어휘, 별칭, 구별 기준, 불확실성, 근거 참조','- COVERAGE.md / video_coverage.csv: 영상 ID, 원본 경로, 선택 수, 장면 모음','- videos/<OID 앞12자리>/: 선택 시각, 장면 모음, 실제 프롬프트, 모델 원본 응답 및 사용 기록','- synthesis/: Luna 통합 프롬프트와 원본 응답','- audit.json: 표본 예산·응답 ID·이미지 해시·어휘 근거·모델 요청 검증','', '## 해석','- HSV 색 분포는 다양한 장면을 고르는 보조 수단으로만 썼습니다. 성능이나 경계 검출 정확도를 평가하지 않았습니다.','- 시간대 앵커, 색 분포 변화, 히스토그램 차이를 섞었습니다. 긴 영상은 최대120개 후보 장면을 훑었고, 이미 완료한 영상은 이전 촘촘한 훑기를 재사용했습니다. 실제 선택 수와 훑은 수는 영상별 기록에 있습니다.','- 정지 장면 표본을 분석했습니다. 전체 동작 순서나 시작·종료 구간을 얻은 결과가 아닙니다.','- 첫 영상은 초기 프롬프트 v1, 이후는 요리 작업 목적을 강조한 v2입니다. 두 프롬프트와 원본 응답을 보존했습니다.','- 원본 영상, 사람 라벨, 앱의 기존 고정 라벨 목록은 수정하지 않았습니다.','- 동작과 가열/비조작 상태를 분리하고 재료명을 어휘에서 제외했습니다. 팀 검토 전 후보입니다.','- support_videos는 통합 모델이 인용한 후보의 영상 파일 수입니다. 전수 빈도·신뢰도나 독립 샘플 수가 아닙니다.','- 화면에 손이 없다는 사실만으로 대기라고 부르지 않습니다. 불꽃·김 등의 가열 근거와 실제 조작을 따로 봅니다.']
editorial=read(BASE/'editorial_adjustments.json')
if editorial:notes.append('- 최종 이름 2개를 정의와 일치하도록 다듬었습니다: 깨 넣기 → 깨서 넣기, 기름에서 조리 중 → 내용물 주변 기포. 모델 통합 원본과 editorial_adjustments.json에 변경 근거를 보존했습니다.')
if excluded:notes.append('- 원시 응답 중 근거 프레임이 없고 어떤 프레임에도 연결되지 않은 비교용 용어 '+str(len(excluded))+'개는 파생 결과에서 제외했습니다. 원시 응답은 보존했습니다.')
(BASE/'REPORT.md').write_text('\n'.join(notes)+'\n',encoding='utf8')
print(json.dumps(report,ensure_ascii=False))
