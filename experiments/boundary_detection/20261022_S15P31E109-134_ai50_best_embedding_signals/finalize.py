"""Finalize only after numeric and visual verification; preserve index prefix."""
import csv,io,pathlib
import temporal as c
H=pathlib.Path(__file__).resolve().parent;R=H.parents[2];out=H/'runs/ai50_signals_v1'
assert c.read(out/'verification.json')['status']=='PASS'
assert c.read(out/'visual-qa.json')['status']=='PASS'
v=c.read(out/'validation_results.json');t=c.read(out/'test_results.json');f=c.read(out/'selection_freeze.json')
result=dict(task='S15P31E109-134',status='experiment_complete_verified_index_pending',reference='unreviewed_ai_only',old32_inputs_used=0,
    selected_method=f['selected_method'],methods={m:dict(validation=v[m]['micro']['1'],development_test=t[m]['micro']['1']) for m in v},
    conclusion='proposal_only_requires_independent_human_reviewed_evaluation',local_uncommitted_unshared=True)
c.dump(out/'result_summary.json',result)
report=out/'report.md';text=report.read_text(encoding='utf-8')
v7=v['fusion7_context']['micro']['1'];t7=t['fusion7_context']['micro']['1'];tg=t['gemma_tcn']['micro']['1'];t6=t['fusion6_context']['micro']['1']
lead=(f"**결론: 이번 AI50 조건에서 7채널 주변 곡선 결합이 개선됐다.** 검증 F1±1초 {100*v7['f1']:.2f}%로 선택된 모델의 개발 테스트 F1은 {100*t7['f1']:.2f}%다. "
      f"Gemma TCN 단독 {100*tg['f1']:.2f}%, 6채널 결합 {100*t6['f1']:.2f}%보다 높았다. 단독 대비 TP는 {tg['tp']}→{t7['tp']}, FP는 {tg['fp']}→{t7['fp']}다. "
      "미검수 AI 참조와 이미 노출된 개발 테스트 4원본의 결과다.\n\n")
first,rest=text.split('\n\n',1);report.write_text(first+'\n\n'+lead+rest,encoding='utf-8')
index=R/'experiments/index.csv';before=index.read_bytes();rows=list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))))
assert not any(r['id']==H.name for r in rows)
(out/'index-before.csv').write_bytes(before)
row=dict(id=H.name,kind='experiment',family='boundary_detection',path=H.relative_to(R).as_posix(),title='AI50 전용 Gemma·KTS·AI50 차분 TCN 신호 곡선 결합',status='completed',
 reference_status='unreviewed_ai_only_original_crossfit_outer_source_group_holdout_development_exposed',report_path=(out/'report.md').relative_to(R).as_posix(),
 depends_on='20261022_S15P31E109-128_modular_ai50;20261022_S15P31E109-133_gemma_kts_signal_context',
 notes='S15P31E109-134;AI50only50sources65clips;old32input0;Gemma2full280BF16;originalOID4foldNOTcollectionOOF;28models11200updates;valSelected='+f['selected_method']+';7curveTestF1='+str(round(100*t['fusion7_context']['micro']['1']['f1'],2))+';unreviewedAIreference;localUncommittedUnshared;API0')
pending=dict(status='pending_other_session_claim',task='S15P31E109-134',purpose='Register completed AI50-only embedding/signal experiment',
 path='experiments/index.csv',blocked_owner='kojh0124',blocked_intent='IVN·Gemma 경계 실험 정리 후 index 등록',
 claim_rejected=True,claim_started_utc='2026-10-22T06:13:55.617Z',seen_index_sha256=c.sha(out/'index-before.csv'),
 index_not_modified_by_this_task=True,proposed_row=row,reconcile='Append this one row only after a new authorized coordination pass obtains the path; preserve all intervening rows.')
c.dump(H/'index-pending.json',pending);c.dump(out/'index_registration.json',pending)
with (out/'report.md').open('a',encoding='utf-8') as stream:
 stream.write('\n## 완료 검증\n\nverification.json과 visual-qa.json이 PASS다. 원본별 crossfit 제외, 정상화 28개 재계산, 소스·가중치 해시, 검증 선택 재현, 별도 Hungarian 매칭, CPU 결합 추론 재현을 확인했다. 외부 20클립 전부와 개발 4클립의 첫 경계 확대, 파이프라인을 시각 확인했다. 같은 세션에서 별도로 계산한 검증이며 독립 사람·에이전트 리뷰는 아니다.\n')
 stream.write('\n공용 experiments/index.csv는 다른 세션이 선점 중이어서 수정하지 않았다. 등록할 행과 차단 사유는 실험 폴더의 index-pending.json에 보존했다. 실험·검증·보고서는 완료했으며 공용 인덱스 등록은 남아 있다.\n')
 stream.write('\n첫 검증은 메모리의 매칭 쌍 tuple과 JSON에서 읽은 list를 그대로 비교해 실패했다. verify.log와 원래 verify.py를 보존하고, verify_v2.py에서 JSON 표현으로 통일해 재검사했다. 학습·선택·검증/테스트 결과 파일과 모델 가중치는 변경하지 않았다. 검증 수리 기록은 verification-repair.json에 있다.\n')
 feature=c.read(H/'features/manifest.json');verification=c.read(out/'verification.json')
 stream.write(f"\nGemma 전체 추출 경과는 {feature['elapsed_s']:.3f}초({feature['elapsed_s']/60:.2f}분), model.encode 합계는 {sum(r['encoder_seconds'] for r in feature['receipts']):.3f}초다. encode 시간에는 CPU 전처리·전송도 포함되며 순수 GPU 커널 시간은 아니다. 새 전체 특징은 21,268프레임이고 사전 점검에서 72장의 추가 인코딩을 수행했다.\n")
 stream.write(f"\n라벨 없는 CPU 진입점에서 28개 점수 배열을 재현했고 최대 CPU/GPU 차이는 {verification['maximum_cpu_gpu_score_error']:.3g}였다. 차분 분기의 두 full-TRAIN 가중치는 기존 실험128과 최대 차이0으로 재현됐다.\n")
c.dump(out/'final_status.json',dict(status='experiment_complete_verified_index_pending',utc=c.now(),report_sha256=c.sha(out/'report.md'),verification_sha256=c.sha(out/'verification.json'),
 result_summary_sha256=c.sha(out/'result_summary.json'),index_registration_sha256=c.sha(out/'index_registration.json'),local_uncommitted_unshared=True))
print(result)
