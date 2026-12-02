"""Curated current Task193 source walkthrough; no experiment/model execution."""
from pathlib import Path
import ast
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / 'tools/code_reader'))
from make_examples import build
from server import digest, validate_lesson

B = HERE.relative_to(REPO).as_posix()
OLD = HERE.with_name('20261027_S15P31E109-193_agy_context_1fps').relative_to(REPO).as_posix()

build('S15P31E109-193', '기존 AI 라벨의 대화 이력에서 고정 개발 비교와 지속 문맥 검증까지', [
 ('audit','1. manifest에서 허용된 과거 영수증만 읽기',B+'/audit.py','def audit(',180,
  'audit.py의 main은 dataset과 human-protocol을 받습니다. audit는 최신 manifest 목록의 clip만 순회하고 phase별 원문 JSON SHA를 기록합니다. 폴더 전체를 학습 데이터로 glob하지 않습니다.',
  '기존 AI100 manifest·phase 영수증, 개발 protocol','conversation/model/usage와2399윈도 감사, 읽은 원본 해시',
  '1fps만 보고 독립 프레임 판독이라고 오해하지 않게 합니다.',
  '서로 다른 conversation ID가 의미 정확도 저하를 증명하나요?','아니요. 대화 단절의 근거이며 윈도 이미지·이전 제안 텍스트는 별도로 존재합니다. 품질 인과는 미확인입니다.'),
 ('prepare','2. 노출된 TRAIN 원본을 SHA와 실제 PTS로 준비',B+'/prepare_context.py','def main(',110,
  '선택한 한 행이 train인지 확인하고 기존 로컬 media SHA가 manifest와 정확히 같은지 검사합니다. ffprobe PTS에서 매초 이후 첫 frame을 고르고 추출 showinfo와 대조합니다. 기존 라벨은 프롬프트에 넣지 않습니다.',
  '기존37.5초 TRAIN clip과 source manifest','38 JPEG, 원본 PTS/target시각, terminal request와 별도 새 protocol',
  '포인터·다른 원본·index를 실제 PTS라고 오인하는 실행을 막습니다.',
  '새 라벨을 만들기 위해 기존 AI라벨을 읽어 알려주나요?','아니요. 실행 전 train 노출와 SHA만 확인하고 실제 이미지·정책·새 context summary만 전달합니다.'),
 ('binding','3. 기존 controller를 별도 run에 묶기',B+'/context_loop.py','def main(',30,
  '검토한 controller 의존 파일 SHA를 검사한 뒤 ROOT만 새 run으로 연결합니다. 기존107 run은 바꾸지 않습니다. 세션 전용 lock은 중복 송신을 막으며 agy 새 process를 시작하지 않습니다.',
  '검증된 controller source pins와 새 ROOT','한 기존세션의 한 serial controller',
  '큐 중복을 두번째 실행으로 바꾸지 않습니다.',
  '이 wrapper가 agy를 새로 실행하나요?','아니요. 기존 controller가 axmap bridge send/result만 사용하며 PID25144와 실제 conversation ID도 검사합니다.'),
 ('dispatch','4. idle·pending 확인 뒤 한 배치만 전송',OLD+'/continue_labeling.py','def run(',100,
  '이전 검증 완료 개수로 다음12프레임을 선택합니다. connected/fullyIdle/idle과 pending 요청 없음을 확인한 뒤 bridge에 전송합니다. 불명확한 receipt는 자동 재요청하지 않습니다.',
  '순서대로 준비한 input manifest와 context summary','기존 AGY 대화의 request ID와 원본 final JSON',
  '살아있는 대화에 강제로 입력하거나 다른 lane과 동시에 송신하지 않게 합니다.',
  'bridge 화면에서 JSON이 잘렸다면 채워서 저장하나요?','아니요. 같은 요청 baseline 이후 원본 transcript_full final content를 사용하고 출처 step/hash를 기록합니다.'),
 ('validate','5. 모델 텍스트와 실제 이미지 열람을 각각 검증',OLD+'/context_driver.py','def validate(',39,
  'validate는 video/session/conversation/chunk와 모든 frame ID/hash/target/PTS를 정확히 비교합니다. 별도 finalize는 read_file tool call과 성공 JPEG 결과를 연결해 이미지 읽기 증거와 raw counters를 보존합니다. 형식 검증은 의미 정확도 검증이 아닙니다.',
  '원본 final JSON, dispatch baseline, manifest','검증된 observations와 별도 image-tool-evidence/context receipt',
  '모델의 읽었다는 말이나 요청 모델 이름을 실제 runtime 증거로 오인하지 않게 합니다.',
  '요청 모델이 Gemini이면 실제 모델 필드도 Gemini인가요?','아니요. provider receipt가 확인되지 않으면 actual_model/usage는 null로 남깁니다.'),
 ('compare','6. 기준을 먼저 고정하고 같은 경계 매칭으로 비교',B+'/compare_dev.py','def main(',100,
  'protocol을 먼저 쓰고 frozen evaluator의 두 함수만 AST에서 가져옵니다. 기존 두 방법의 저장 지표가 재현되는지 확인하고 completed contextual draft의 문자열 전환점 및 HSV top13을 같은 source/ref/tolerance로 비교합니다.',
  '107초 개발영상, 고정된 기존 사람 경계, 저장 예측과 새 후보','±1/3/5초 위치 일치도와 HSV 입력처리 구간 시간',
  '다른 원본이나 모델 전체 지연을 섞어 개선률을 만들지 않게 합니다.',
  '한 영상에서 contextual F1이 높으면 전체 모델을 승격하나요?','아니요. 개발영상 한 편의 위치 진단이며 의미 정확도·일반화·동일범위 비용/지연은 미평가입니다.'),
 ('event-policy','7. 같은 단계와 현재 이벤트를 별도로 기록',B+'/event_context_loop.py','HERE = Path',160,
  '기존38이미지 SHA와 원본 PTS를 재사용하되 label cache는 재사용하지 않습니다. 각 관측의 event_kind·stage_label·event_label·재료 identity 상태를 따로 요구합니다. primary label이 현재 event 또는 stage와 일치하는지 검사한 뒤에만 기본 validator에 넘깁니다. 형식 통과는 의미 정확도 통과가 아닙니다.',
  '기노출 TRAIN38장과 이전 교정 노출을 명시한 새 policy','38개 관측과38개 event assertions 및 불확실성 sidecar',
  '짧은 transfer 병합과 일시 정리 동작의 과분할을 분리해 봅니다.',
  'appearance-only/null을 지키면 자연어도 모두 사실인가요?','아니요. 구조적 일관성만 검증합니다. 재료·조리 상태의 자연어 추정과 사람이 정한 경계는 별도 검수가 필요합니다.'),
 ('schema-recovery','8. 거절 원문 보존에서 소유자 API등록까지',B+'/recover_event_schema.py','def output_schema(',220,
  '24..35초 응답의 schema drift는 수락되지 않았습니다. 원본 dispatch/result를 보존하고 schema-repair와 accepted-files 포인터로1회 교정합니다. 마지막2이미지의 유효 prompt/schema SHA는 전송 전에 기록합니다. 별도 adapter는 새 라벨을 만들지 않고 path-free Task214 DTO로 옮기며, publisher는 ownerGET·같은 key replay·역할 거부를 실제 확인합니다. 구간연결은 관측을 바꾸지 않는 별도 파생 제안입니다.',
  '거절 원문·정확한 JSON Schema·sourceSHA·이미지 읽기 증거','교정 receipt, 구간 후보, owner-scoped metadata와 실제HTTP receipt',
  '임의 alias 보정과 연구 metadata의 고객 처리결과 위장을 막습니다.',
  '107초 연구 metadata가60초 media input_ref가 되나요?','아니요. 별도 고객 업로드·소유자 grant·지원 native schema가 없으면 고객 publication 권한이 생기지 않습니다.')
], [
 {'from':'binding','to':'dispatch','kind':'calls','source_ids':['binding'],'explanation':'context_loop.main이 controller.run()을 직접 호출합니다.'},
 {'from':'dispatch','to':'validate','kind':'calls','source_ids':['dispatch'],'explanation':'완료 원본 JSON을 저장한 뒤 validate(index, path)를 호출합니다.'},
 {'from':'prepare','to':'dispatch','kind':'data_flow','source_ids':['prepare','dispatch'],'explanation':'준비한 protocol/request/progress 파일을 controller가 읽습니다. 준비 함수가 controller를 직접 호출하는 관계는 아닙니다.'},
 {'from':'validate','to':'compare','kind':'reading_order','source_ids':['validate','compare'],'explanation':'검증·export된 완료 초안은 별도 compare 실행의 입력입니다. compare가 모델을 호출하지 않습니다.'},
 {'from':'event-policy','to':'validate','kind':'calls','source_ids':['event-policy'],'explanation':'v2 validate가 event 관계를 검사한 뒤 캡처한 context_driver.validate를 호출합니다.'},
 {'from':'schema-recovery','to':'event-policy','kind':'calls','source_ids':['schema-recovery'],'explanation':'strict_validate가 정확한 root 필드를 확인한 뒤 trial.validate를 호출합니다.'}
])

lesson_path=REPO/'tools/code_reader/lessons/S15P31E109-193.json'
lesson=json.loads(lesson_path.read_text(encoding='utf-8'))
for source_id,filename,marker in [('interval-rule','derive_stage_bridge.py','derive'),('draft-adapter','adapt_research_draft.py','adapt'),('owner-http','publish_research_draft.py','main'),('spatial-alternatives','compare_spatial.py','main'),('candidate-support','audit_candidate_support.py','main'),('cached-embedding','compare_cached_embedding.py','main'),('output-budget','audit_output_budget.py','main'),('reference-granularity','audit_reference_granularity.py','main'),('second-train-pilot','train_pilot.py','*'),('draft-export','audit_export.py','main'),('pilot-clocks','pilot_measurements.py','main'),('customer-publisher','publish_customer_snapshot.py','*'),('development-pilot','dev_context_pilot.py','*'),('development-evaluation','evaluate_dev_context.py','*'),('tool-scope-audit','audit_tool_scope.py','*'),('label-structure','audit_label_structure.py','*'),('metric-conditions','compare_metric_conditions.py','*'),('metric-wire','verify_metric_wire.py','*')]:
    path=HERE/filename;tree=ast.parse(path.read_text(encoding='utf-8'))
    if marker=='*':start,end=1,len(path.read_text(encoding='utf-8').splitlines())
    else:
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==marker);start,end=node.lineno,node.end_lineno
    lesson['sources'][source_id]={'path':path.relative_to(REPO).as_posix(),'sha256':digest(path.read_bytes()),'start_line':start,'end_line':end}
    slot=2 if source_id in ('second-train-pilot','development-pilot') else 4 if source_id=='draft-export' else 5 if source_id in ('spatial-alternatives','candidate-support','cached-embedding','output-budget','reference-granularity','development-evaluation') else -1
    lesson['steps'][slot]['source_ids'].append(source_id)
lesson['steps'][5]['explanation']+=' compare_spatial은 같은3파일 RGB/PTS를 parent와 일치시킨 뒤 고정 RGB/명암보정/gray-gradient3조건을 계산하고 독립 graph 매칭으로 검산합니다. 모두 mobile보다 낮아 전환하지 않았습니다.'
lesson['steps'][5]['explanation']+=' candidate-support는 후보 support와 일대일 recall을 구분합니다. cached-embedding은 원래 receipt SHA와 일치하는 MobileNet 캐시만 읽어 새 추론 없이 고정 cosine 조건을 계산합니다. 두 CLI 모두 기존 run을 수정하지 않습니다.'
lesson['steps'][2]['explanation']+=' 두번째 TRAIN pilot은 prepare/run/export 명령을 분리하고 최대3배치·새 영상 상태 초기화를 명시합니다. 같은 기존 대화를 쓰되 다른 영상의 재료·도구 상태를 증거로 재사용하지 않습니다.'
lesson['steps'][4]['explanation']+=' audit_export는 입력의 실제 total_samples와 SHA/PTS/도구 영수증·문맥 체인을 독립 확인합니다. 준비·export helper의 기존38장 버전은 source-snapshots에 보존했습니다.'
lesson['steps'][-1]['explanation']+=' pilot_measurements는 bridge host log의 시계와 순수 모델 시간을 구분합니다. 별도 customer publisher는 source preflight GET과 실제 grant tuple이 필요한 단일 POST를 분리하며, durable intent로 불명 응답 재시도를 막습니다. 동의·업로드·worker를 생성하지 않습니다.'
lesson['steps'][2]['explanation']+=' development-pilot은 이전 decode개발3편 중 다음120초 원본을 별도 run에 묶습니다. 기존 정답 라벨은 모델 입력에 제공하지 않으며 최대10배치·교정0으로 제한합니다.'
lesson['steps'][5]['explanation']+=' development-evaluation은120장 완료 후에만 고정 mask·사람 경계·baseline/mobile을 동일 매칭으로 비교합니다. ±3초를 주 지표로 사전 고정하고 원본 라벨 정확도·독립 최종 평가와 구분합니다.'
lesson['snapshot']['dirty']=any(
    (r:=subprocess.run(['git','show','HEAD:'+ref['path']],cwd=REPO,capture_output=True)).returncode or r.stdout!=(REPO/ref['path']).read_bytes()
    for ref in lesson['sources'].values())
lesson['snapshot']['digest']=digest(json.dumps({k:lesson[k] for k in ['sources','steps','edges']},sort_keys=True,ensure_ascii=False).encode())
lesson['action']['snapshot_digest']=lesson['snapshot']['digest']
lesson['limitations'].append('Task218 worker는 별도 소유 MR/reading입니다. 이 자료는 Task193 연구와 owner metadata 연결을 설명하며 live rollout을 실행하지 않습니다.')
validate_lesson(lesson)
lesson_path.write_bytes((json.dumps(lesson,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
print('extended pinned sources',len(lesson['sources']),lesson['snapshot']['digest'])
