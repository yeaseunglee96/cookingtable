"""Append one index row with an unchanged-prefix audit; retain raw run status."""
import csv
import io
import json
import pathlib
import core_snapshot as c

HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parents[2];out=HERE/'runs/signal_context_v1'
verification=c.read(out/'verification.json');assert verification['status']=='PASS'
index=ROOT/'experiments/index.csv';before=index.read_bytes();rows=list(csv.DictReader(io.StringIO(before.decode('utf-8-sig'))))
assert not any(r['id']==HERE.name for r in rows)
evidence=out/'index-before.csv';assert not evidence.exists();evidence.write_bytes(before)
row=dict(id=HERE.name,kind='experiment',family='boundary_detection',path=HERE.relative_to(ROOT).as_posix(),
         title='Gemma TCN·KTS 신호 곡선 문맥 학습과 same-point 비교',status='completed',
         reference_status='individual_reviewed_true_personal_fixed_split_development_exposed',
         report_path=(out/'report.md').relative_to(ROOT).as_posix(),depends_on='20261021_S15P31E109-116_gemma_fixed_split',
         notes='S15P31E109-133;18models7200updates;4foldGroupOOF;2seeds;valFusionF151.61;devTestFusion34.48vsTCN36.36vsPoint37.59;TP14to25FP17to74;noEstablishedContextGain;6labelFreeCPUReplay;260independentGreedyRows;60KTSobjectiveChecks;localUncommittedUnshared;API0')
buffer=io.StringIO(newline='');csv.DictWriter(buffer,fieldnames=list(rows[0]),lineterminator='\n').writerow(row)
added=(b'' if before.endswith(b'\n') else b'\n')+buffer.getvalue().encode('utf-8')
index.write_bytes(before+added)
afterrows=list(csv.DictReader(io.StringIO(index.read_text(encoding='utf-8-sig'))))
assert afterrows[:-1]==rows and afterrows[-1]==row and index.read_bytes().startswith(before)
c.dump(out/'index_registration.json',dict(status='local_index_appended',before_sha256=c.sha(evidence),after_sha256=c.sha(index),
       before_rows=len(rows),after_rows=len(afterrows),previous_rows_unchanged=True,new_row=row))
report=out/'report.md'
with report.open('a',encoding='utf-8') as f:
    f.write('\n## 완료 검증\n\nverification.json PASS: 입력·소스·체크포인트 해시, 18개 정상화 재계산, OOF그룹 제외, 검증 임계값 재선택 일치, 과거 Gram-KTS와60사례 목적함수 일치, 별도 greedy 매칭260행, 라벨 없는 CPU6편 재현(최대오차2.92e-6<1e-5), 수학 테스트6개 통과. 전체12개 실제 곡선 이미지와 파이프라인 이미지에서 글꼴·범례·시각축·줄바꿈을 육안 확인했다. 같은 세션의 별도 계산 검증이며 독립 사람/에이전트 리뷰는 아니다.\n')
c.dump(out/'final_status.json',dict(status='complete_verified',utc=c.now(),conclusion='hold_no_established_fusion_context_gain',
       verification_sha256=c.sha(out/'verification.json'),report_sha256=c.sha(report),index_registration_sha256=c.sha(out/'index_registration.json'),
       visual_qa='pipeline plus all12 plots contact sheet and fullsize zoom inspected',git_state='local uncommitted unshared',paid_calls=0))
print(json.dumps(c.read(out/'index_registration.json'),ensure_ascii=False))
