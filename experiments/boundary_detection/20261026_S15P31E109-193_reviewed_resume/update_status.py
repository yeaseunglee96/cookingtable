"""Atomic user-facing status, separate from immutable run receipts."""
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
H=Path(__file__).resolve().parent
v={'schema_version':'1.0','updated_at':datetime.now(timezone.utc).isoformat(),'role':'model_research','phase':'paper_rescue_v1_report',
   'state':'ROUND_COMPLETE','current_action':'논문 기반 제한 회차와 검산·보고서 확인을 완료하고 조율 세션에 전달','run_id':'paper_rescue_v1',
   'progress':{'completed':3,'total':3,'unit':'검산 방법군'},
   'latest_result':{'precision':.4042145593869732,'recall':.7377622377622378,'f1':.5222772277227723,'tp_delta':21,'fp_delta':31,
                    'interpretation':'개발 내부 F1·재현율 증가, 정밀도 미세 감소. 운영 승격 없음'},
   'evidence_paths':['runs/paper_rescue_v1/protocol.json','runs/paper_rescue_v1/results.json','runs/paper_rescue_v1/completion.json',
                     'verification_paper.json','synthetic_rtp_verification.json','method_report.html','summary_paper.json'],
   'next_action':'출처 정리와 새 FP·FN 영상 확인을 다음 가설로 제안. 추가 회차는 조율 지시에 따라 진행',
   'limitations':['기노출 개발16편의 내부 결과로 독립 최종평가 아님','원본8편은 LFS 포인터. 전체 디코드·속도 미측정',
                  '원논문 재현이 아닌 자체 응용','운영 배포·승격·Git push 없음']}
if '--case-analysis' in sys.argv:
    v.update({'phase':'case_diagnostic_v1','state':'ANALYZING_CASES','current_action':'추가 예측의 매칭 변화와 원본 가용 사례의 실제 화면을 분리 진단 중',
        'run_id':'case_diagnostic_v1','progress':{'completed':None,'total':None,'unit':'영상 사례'},
        'next_action':'원본 가용 사례만 직접 확인한 뒤 새 가설·문헌·반증 조건을 고정',
        'evidence_paths':['runs/case_diagnostic_v1/protocol.json','runs/paper_rescue_v1/results.json','summary_paper.json']})
if '--video-v2' in sys.argv:
    v.update({'phase':'video_compare_v2_extraction','state':'RUNNING','current_action':'v1 프레임 중복 선택 실패를 보존하고 연속16 actual-PTS 정책의 v2 추출을 실행 중',
        'run_id':'video_compare_v2','progress':{'completed':0,'total':8,'unit':'원본 영상'},
        'latest_result':{'smoke':'batch1/2 통과','previous_attempt':'video_compare_v1 FAILED, 품질 지표 생성 전','sampling_verification':'저장 actual PTS의59개 유효창 통과'},
        'next_action':'같은 가용8편에서 두 표현의 특징을 추출한 뒤 고정 조건으로 비교',
        'evidence_paths':['runs/video_compare_v1/failure.json','runs/video_compare_v1/sampling_failure_addendum.json','verification_video_sampling.json','runs/video_compare_v2/protocol.json'],
        'limitations':['16편 전체 점수와 분리하는 가용8편 pilot','sampling 정책 변경: 최근접 시작점부터 연속16프레임, 품질 결과를 보고 바꾼 것 아님','원본8편은 포인터로 제외 목록을 사전고정','미래 최대3.5초 문맥·높은 프레임 예산, 최종평가 봉인']})
    progress_path=H/'runs/video_compare_v2/progress.json'
    if progress_path.exists():
        actual=json.loads(progress_path.read_text('utf-8'))
        v['progress'].update({'completed':actual['completed'],'total':actual['total']})
if '--video-verifying' in sys.argv:
    results=json.loads((H/'runs/video_compare_v2/results.json').read_text('utf-8'))
    v.update({'phase':'video_compare_v2_verification','state':'VERIFYING','current_action':'가용8편 두 표현의 추출·제한비교 완료. 실제16프레임 범위와 입력 대응·매칭을 검산 중',
        'run_id':'video_compare_v2','progress':{'completed':8,'total':8,'unit':'원본 영상'},
        'latest_result':{k:x['micro']['3'] for k,x in results.items()},
        'next_action':'가용8편 비교를16편 결과와 분리해 검산·보고하고 다음 표현 가설의 근거를 정리',
        'evidence_paths':['runs/video_compare_v2/completion.json','runs/video_compare_v2/results.json','runs/video_compare_v2/extraction_receipts.json','verification_video_sampling.json'],
        'limitations':['R3D18 전fold 부모fallback, 영상 표현 개선 미확인','2D대조 precision 증가·recall/F1감소로 tradeoff','가용8편/3그룹 내부 결과이며16편 전체·최종평가 아님','더 높은 프레임예산·미래3.5초·다른capacity/pretraining/normalization']})
tmp=H/'live_status.json.tmp';tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(H/'live_status.json')
