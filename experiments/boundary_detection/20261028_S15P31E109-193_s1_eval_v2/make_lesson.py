"""Code-reading walkthrough for this experiment: tools/code_reader/lessons/S15P31E109-193.json.

Line ranges come from the AST of the current files (whole function or class), hashes from their raw bytes, so a later
edit makes the reader answer 409 instead of showing a stale explanation. Re-run after code changes and re-check the text.
The previous Task193 walkthrough (context_rules_pilot) stays in Git history.
"""
import ast
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REL = HERE.relative_to(ROOT).as_posix()
KEY = 'S15P31E109-193'

SOURCES = {  # id: (file relative to this folder, function or class names; the range spans first to last)
    'rules-seq': ('rules.py', ['seq_labels', 'boundaries']),
    'rules-main': ('rules.py', ['main']),
    'eval-track': ('eval_v2.py', ['load_track', 'set_prf', 'random_preds']),
    'eval-budget': ('eval_v2.py', ['nms_topk']),
    'eval-seg': ('eval_v2.py', ['segments', 'seg_f1', 'rep_recall']),
    'eval-main': ('eval_v2.py', ['evaluate']),
    'm-s11': ('methods_v2.py', ['load_state', 'state_of', 'window', 'delta_cols', 's11_state_stack']),
    'm-s12': ('methods_v2.py', ['TCN', 's12_tcn']),
    'probe': ('probe_repr.py', ['reps', 'main']),
    'lat-run': ('s1_latency.py', ['decode_1fps', 'decode_4fps', 'Embedder', 'train_s5', 'run']),
    'lat-decode': ('decode_variants.py', ['timed', 'variants']),
    'review-sample': ('runs/r3_review_50/make_review.py', ['main']),
    'review-frames': ('runs/r3_review_50/make_frames.py', ['main']),
}

STEPS = [
    dict(id='rules', title='1. 정답을 목적별로 나누기', source_ids=['rules-seq', 'rules-main'],
         explanation='AI 문맥 라벨의 초당 동작 이름을 조리 단계용 R4 순서로 바꿉니다. 조리 동작은 이름을 남기고, 조리가 아닌 초는 모두 non_cook 하나로 묶고, 1초 깜빡임은 앞뒤에 흡수합니다. 라벨이 바뀌는 초가 경계입니다. main은 같은 클립·같은 라벨 초에 r4_cook(조리 여부)과 조리 구간·반복 회차를 붙여 저장합니다.',
         input='../20261028_S15P31E109-193_s1_context_f1/data/context_labels.json (R0, 34원본)',
         output='data/context_labels_R4.json (경계 561개, 프로토콜 미준수 제외 후 531개), data/cook_runs.json (조리 구간 340개, 재시작 176개)',
         reason='촘촘한 R0 하나로 채점하면 손 동작 전환이 대부분이라 조리 단계 성능을 따로 볼 수 없었습니다.',
         question='손 이동 → 대기 전환은 R4에서 경계인가요?',
         answer='아닙니다. 둘 다 non_cook으로 묶이므로 라벨이 바뀌지 않습니다. R3에서는 경계로 남습니다.', next=['track']),
    dict(id='track', title='2. 같은 개수 무작위와 비교할 판 만들기', source_ids=['eval-track'],
         explanation='load_track은 정답 파일마다 후보 초(앞 초도 라벨이 있는 초), 정답 경계, 라벨 구간을 만듭니다. random_preds는 방법이 낸 개수와 같은 개수를 같은 후보 초에서 무작위로 뽑습니다. set_prf는 bench.match의 일대일 매칭으로 P/R/F1을 셉니다.',
         input='R4·R3·R0 정답 파일', output='클립별 refs·cand·spans·minutes',
         reason='촘촘한 정답에서는 무작위도 F1이 높으므로, 같은 후보 초·같은 개수에서 무작위 점수를 빼야 방법 차이가 보입니다.',
         question='무작위 기준선은 어디에서 점을 뽑나요?',
         answer='방법과 같은 후보 초(cand)에서만 뽑습니다. 라벨이 없는 초는 쓰지 않습니다.', next=['kappa']),
    dict(id='kappa', title='3. 보정 F1과 예산별 recall', source_ids=['eval-main', 'eval-budget'],
         explanation='evaluate는 방법의 held-out 예측으로 F1을 내고, 같은 개수 무작위 100회 평균 F1로 kappa = (F1 − 무작위)/(1 − 무작위)를 계산합니다. 점수가 있으면 nms_topk로 분당 K개만 남겨 같은 출력 개수에서 recall을 비교합니다. 억제 거리는 조리 단계 2초, 손 동작 1초입니다.',
         input='runs/*.json에 저장된 예측과 점수', output='runs/eval_v2.json의 tol0/1/3, budget, segments, repetition',
         reason='방법마다 운영점의 출력 개수가 달라 F1만으로는 공정하지 않습니다.',
         question='손 동작 트랙의 억제 거리를 1초로 둔 이유는?',
         answer='손 동작 정답 경계의 68%가 1초 간격이라, 2초로 억제하면 recall 상한이 무작위보다 낮아졌기 때문입니다.', next=['seg']),
    dict(id='seg', title='4. 구간 F1과 반복 회차', source_ids=['eval-seg'],
         explanation='segments는 경계로 라벨 구간을 자르고, seg_f1은 MS-TCN식 IoU 매칭으로 구간 F1을 셉니다. rep_recall은 조리 동작이 이미 한 번 나온 뒤 다시 시작되는 초를 몇 개 잡는지 셉니다.',
         input='경계 예측, data/cook_runs.json', output='segments 0.1/0.25/0.5, over_segmentation, repetition',
         reason='반복 동작 검출을 별도 지표로 보고 싶다는 요청이 있었습니다.',
         question='운영점 반복 recall 0.96은 좋은 결과인가요?',
         answer='아닙니다. 무작위도 0.84입니다. 같은 예산(분당 4개)에서는 0.47 대 0.39입니다.', next=['s11']),
    dict(id='s11', title='5. 새 방법 S11: 조리 상태를 먼저 예측', source_ids=['m-s11'],
         explanation='학습 fold 안에서 HGB로 초당 조리 여부를 예측합니다(inner OOF로 누수 방지). 그 확률의 앞뒤 변화량 창을 S5 특징에 더해 경계 HGB를 다시 학습합니다.',
         input='S5 특징, r4_cook', output='runs/R4_v2.json, runs/R0_v2.json의 S11_state_stack',
         reason='조리 단계 경계는 조리 상태가 바뀌는 곳이라는 가설입니다.',
         question='S11이 S5를 넘지 못한 이유는?',
         answer='상태 예측 자체가 AUC 0.70 수준이라 변화량도 화면 변화와 비슷한 정보만 담았습니다(5.3절 진단).', next=['s12']),
    dict(id='s12', title='6. 새 방법 S12: 시퀀스 TCN', source_ids=['m-s12'],
         explanation='6층 팽창 1D 합성곱이 클립 전체를 보고 경계(가우시안 σ=1 목표)와 조리 상태 두 출력을 냅니다. fold마다 60 epoch, CUDA에서 학습합니다.',
         input='S5 초당 특징 시퀀스', output='runs/R4_v2.json, runs/R0_v2.json의 S12_tcn',
         reason='MS-TCN류 시간 모델이 문맥을 쓰면 나아질지 확인했습니다.',
         question='S12 점수 곡선이 조리 구간 내내 높은 이유는?',
         answer='확인하지 않았습니다. 34원본에 비해 모델이 커서 상태 출력 쪽으로 과적합했다고 추정합니다.', next=['probe']),
    dict(id='probe', title='7. 원인 진단: 표현이 조리 중을 아는가', source_ids=['probe'],
         explanation='reps가 MobileNet·ConvNeXt·CLIP·움직임 창 등 표현을 만들고, main이 원본 단위 5-fold로 초당 조리 여부 AUC를 HGB와 로지스틱으로 잽니다.',
         input='캐시된 초당 특징, r4_cook', output='runs/probe_repr.json',
         reason='방법을 더 바꾸기 전에 입력 신호의 상한을 확인했습니다.',
         question='모든 표현이 0.72~0.75에서 멈췄다는 것은 무엇을 시사하나요?',
         answer='정답 자체의 일관성이 상한일 가능성입니다. 추정이며 사람 검수로 확인할 대상입니다.', next=['latency']),
    dict(id='latency', title='8. 10분 영상 처리 시간', source_ids=['lat-run', 'lat-decode'],
         explanation='run은 디코드 1fps, 차분, MobileNet 임베딩, 디코드 4fps, 움직임, HGB 점수를 단계별로 time.perf_counter로 잽니다. decode_variants는 두 번 디코드와 split 필터로 한 번 디코드해 나누는 방식을 스레드 수·NVDEC별로 비교합니다.',
         input='10분 720p·1080p 영상 1편', output='runs/latency/pc_720p.json, pc_1080p.json, decode_pc.json',
         reason='앱 배치(폰·서버·GPU)를 정하려면 단계별 시간이 필요합니다.',
         question='GPU를 쓰면 빨라지나요?',
         answer='아닙니다. 시간의 90% 이상이 디코드이고 임베딩은 1~4초뿐입니다.', next=['review']),
    dict(id='review', title='9. 사람 검수용 경계 50개', source_ids=['review-sample', 'review-frames'],
         explanation='make_review는 R3 경계 883개에서 원본당 최대 3개, seed 20261028로 50개를 뽑아 경계 −6~+5초 영상과 초당 라벨을 만듭니다. make_frames는 그 영상에서 초당 1장을 뽑아 라벨과 함께 보여 주는 페이지를 만듭니다.',
         input='R3 경계, 원본 영상 캐시', output='runs/r3_review_50/index.html, frames.html, clips/, images/',
         reason='표현 진단이 정답 품질을 의심하게 했으므로 사람이 직접 판단할 자료가 필요합니다.',
         question='답변은 어디에 저장되나요?',
         answer='브라우저 저장소에만 남습니다. 답변 내보내기로 JSON을 받아 전달해야 합니다. AI 라벨을 사람 검수로 표시하지 않습니다.', next=[]),
]
EDGES = [
    dict(**{'from': 'rules', 'to': 'track', 'kind': 'data_flow', 'source_ids': ['rules-main', 'eval-track'], 'explanation': 'rules.py가 쓴 data/context_labels_R4.json을 load_track이 읽습니다.'}),
    dict(**{'from': 'track', 'to': 'kappa', 'kind': 'calls', 'source_ids': ['eval-track', 'eval-main'], 'explanation': 'evaluate가 set_prf와 random_preds를 직접 호출합니다.'}),
    dict(**{'from': 'kappa', 'to': 'seg', 'kind': 'calls', 'source_ids': ['eval-main', 'eval-seg'], 'explanation': 'evaluate가 seg_f1과 rep_recall을 직접 호출합니다.'}),
    dict(**{'from': 's11', 'to': 'kappa', 'kind': 'data_flow', 'source_ids': ['m-s11', 'eval-main'], 'explanation': 'S11 예측·점수가 runs/R4_v2.json에 저장되고 evaluate가 읽습니다.'}),
    dict(**{'from': 's12', 'to': 'kappa', 'kind': 'data_flow', 'source_ids': ['m-s12', 'eval-main'], 'explanation': 'S12 예측·점수가 runs/R4_v2.json에 저장되고 evaluate가 읽습니다.'}),
    dict(**{'from': 'rules', 'to': 'probe', 'kind': 'data_flow', 'source_ids': ['rules-main', 'probe'], 'explanation': 'probe_repr.py가 r4_cook을 초당 조리 여부 정답으로 씁니다.'}),
    dict(**{'from': 'seg', 'to': 's11', 'kind': 'reading_order', 'source_ids': ['eval-seg', 'm-s11'], 'explanation': '평가 정의를 읽은 뒤 새 방법으로 넘어가는 읽기 순서입니다.'}),
    dict(**{'from': 'probe', 'to': 'latency', 'kind': 'reading_order', 'source_ids': ['probe', 'lat-run'], 'explanation': '원인 진단 다음에 처리 시간을 읽는 순서입니다.'}),
    dict(**{'from': 'latency', 'to': 'review', 'kind': 'reading_order', 'source_ids': ['lat-decode', 'review-sample'], 'explanation': '마지막으로 사람 검수 자료를 읽는 순서입니다.'}),
]


def digest(b):
    return hashlib.sha256(b).hexdigest()


def main():
    sources = {}
    for sid, (f, names) in SOURCES.items():
        raw = (HERE / f).read_bytes()
        nodes = {n.name: n for n in ast.parse(raw.decode('utf-8')).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        sources[sid] = dict(path=f'{REL}/{f}', sha256=digest(raw), start_line=min(nodes[n].lineno for n in names),
                            end_line=max(nodes[n].end_lineno for n in names))
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(['git', 'status', '--porcelain', '--', REL], cwd=ROOT, text=True).strip())
    d = digest(json.dumps({'sources': sources, 'steps': STEPS, 'edges': EDGES}, sort_keys=True, ensure_ascii=False).encode())
    lesson = dict(schema_version='1.0', id=KEY, title='S1을 목적별로 나눠 무작위와 비교하면 얼마나 나은가, 10분 영상은 몇 초인가',
                  jira_url=f'https://ssafy.atlassian.net/browse/{KEY}',
                  snapshot=dict(head=head, dirty=dirty, digest=d, mode='worktree-file-hashes'),
                  sources=sources, steps=STEPS, edges=EDGES,
                  action={'type': 'code_reading.open', 'method': 'GET', 'href': '/read/' + KEY, 'walkthrough_id': KEY,
                          'snapshot_digest': d},
                  limitations=['에이전트가 코드를 읽고 작성한 설명입니다. 호출 그래프를 자동 분석한 것이 아닙니다.',
                               'bench.py(앞선 실험)의 fold·디코더 코드는 여기 포함하지 않았습니다. 그 실험 폴더의 README를 봅니다.',
                               '병렬 세션 폴더 hand/, unsup/, video/의 코드는 각 README에 읽는 순서가 있습니다.',
                               '코드 파일이 바뀌면 409로 멈춥니다. 읽음 표시는 이해·승인·MR 허가가 아닙니다.'])
    out = ROOT / 'tools/code_reader/lessons' / f'{KEY}.json'
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('wrote', out.relative_to(ROOT).as_posix(), d[:12], 'dirty' if dirty else 'clean')


if __name__ == '__main__':
    main()
