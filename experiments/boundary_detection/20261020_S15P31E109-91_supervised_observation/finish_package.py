"""Package the completed S1 experiment without changing source data."""
from pathlib import Path
import csv, hashlib, io, json, shutil, subprocess, sys, zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
HERE.joinpath('README.md').write_text("# 검수 경계 기반 S1 지도 학습 · 완료\n\n[Jira S15P31E109-91](https://ssafy.atlassian.net/browse/S15P31E109-91)\n\n청경채 새 검수본을 포함해 41편·42개 개인 참조·525개 체크 구간으로 차분, MobileNet 벡터, DINO 벡터와 결합 S1을 학습했다. 동일 영상·출처는 같은 폴드에 묶었다. 공통 32편(419개 내부 경계)과 확장 41편(483개)을 별도 보고한다. 원본 라벨이나 검수 체크는 변경하지 않았다.\n\n영상마다 고유 프레임 수를 정확히 맞춘 2,269장 비교에서 A는 native DINO PELT RBF 38.3%, 균일 프레임 쌍 9.6%, 차분 TCN 48.4%, 소형 벡터 TCN 52.1%, 소형 결합 TCN 51.5%, DINO 결합 TCN 54.3%였다. **저예산 S1의 추가 가치는 확인했지만, 고예산에서는 균일 선택이 더 강한 구간이 있다.**\n\n- [최종 비교 보고서](runs/20261020_full41_comparison_v2/report.md) · [판단·모델·실패 사례](CONCLUSION.md)\n- [A–고유 프레임 곡선](runs/20261020_full41_comparison_v2/budget_curves.png)\n- [최종 전체 자료 학습 모델 설명](runs/20261020_final41_s1_v1/protocol.json)\n- [41편 사례 점검](runs/20261020_visual_cases41_v2/assistant_visual_review.md)\n- [현재 체크 자료 감사](runs/20261020_cohort_audit_v2/cohort.json)\n\n## 해석\n\nA는 `left < 사람 경계 <= right`이며 `right-left <= 1초`인 관측 기회다. 의미·의도·동작명·최종 분할 정확도가 아니다. 예산은 중복 제거한 관측 프레임 수다. 전체 영상의 2fps 특징 추출 비용은 별도다. 생성형/VLM API 호출은 0회다.\n\n결과는 이미 개발에 노출된 자료의 출처 그룹 교차 검증이다. 독립 최종 테스트로 부르지 않는다. v1의 영상 끝 반올림 경계 오류를 정정하고 체크포인트 선택까지 다시 실행한 **v2만 최종 수치**로 사용한다. 과거 실행은 그대로 보존했다.\n\n## 소형 모델 실행\n\nPython 3.12 / torch 2.7.1 / torchvision 0.22.1 환경을 사용했다. Windows GPU 환경 전체는 `environment-lock-windows.txt`에 기록했다. 최소 추론 의존성은 torch, torchvision, numpy, opencv-python-headless, imageio-ffmpeg다. PyTorch는 해당 장비의 CUDA/CPU 빌드에 맞춰 설치한다.\n\n저장소 또는 공유 ZIP 루트에서 실행한다. 출력 파일이 이미 있으면 덮어쓰지 않는다.\n\n```powershell\n$s1 = 'experiments/boundary_detection/20261020_S15P31E109-91_supervised_observation'\npython \"$s1/predict_video.py\" --video 'INPUT.mp4' --checkpoint \"$s1/runs/20261020_final41_s1_v1/small_s1.pt\" --encoder \"$s1/runs/20261020_final41_s1_v1/mobilenet_encoder.pt\" --budget-fps 0.25 --output 's1-observations.json'\n```\n\n출력은 2fps의 시각별 S1 점수와 선택 시각이다. 가변 프레임 영상은 실제 길이를 `--duration-s`로 명시할 수 있다. 인코더 가중치는 로컬에서 읽는다. 최종 전체 자료 학습 가중치 자체의 일반화 점수는 따로 측정하지 않았으며, 위 수치는 같은 레시피의 OOF 모델 결과다. 현재 CLI는 오프라인 VOD 프로토타입이며 일괄 디코딩하므로 매우 긴 영상에는 메모리 사용량도 확인해야 한다.\n\n## 재현·검증\n\n정식 학습 실행은 `20261020_full41_mobile_v2`, `20261020_full41_dino_v2`, 비학습은 `20261020_nonlearned_dino_rbf_41_v2`, 전체 자료 최종 모델은 `20261020_final41_s1_v1`이다. 각 protocol, 학습/검증/평가 목록, 해시, 체크포인트, OOF 점수, 선택 프레임을 보존했다. `corrected_pipeline.py`, `train_v2.py`, `baselines_v2.py`, `report_v2.py`가 수정된 실행 코드다. 기존 실행 폴더에는 덮어쓰지 않는다.\n\n두 인코더 합계 96개 분할 영수증, 선택 조건 17,666개, 참조 포착 판정 218,284개를 독립 재계산하고 OOF 시드 평균도 다시 조립했다. 원영상 추론과 캐시 특징 추론은 432개 시점에서 점수 차이 0, 선택 시각 동일로 검산했다.\n\n코드는 로컬 미커밋 상태다. 보고서·곡선·소형 모델 공유 묶음은 Jira 첨부로 공유하며 Git 푸시·병합은 하지 않았다. 팀 공유용 한 장 파이프라인은 별도 [S15P31E109-92](https://ssafy.atlassian.net/browse/S15P31E109-92)에 PNG/SVG로 첨부했다.\n",encoding='utf-8')
HERE.joinpath('CONCLUSION.md').write_text("# S1 실험 판단 · 2026-10-20\n\n현재 소형 모델은 **저예산에서 알려진 사람 경계의 전후 모습을 확보하는 신호 검출기**로 다음 실험에 사용할 근거가 있다. 의미를 이해하는 조리 단계 모델이 완성됐다는 결과는 아니다. 소형부터 시작하자는 방향을 유지하고, 큰 DINO 모델은 비교군으로 남기는 것을 제안한다.\n\n## 같은 관측 수에서 얻은 효과\n\n41편 각각의 native PELT RBF가 실제로 고른 고유 프레임 수와 모든 방법의 관측 수를 영상별로 맞췄다. 합계 2,269장에서 아래 결과를 얻었다. A는 참조별 포착률을 영상 안에서 평균한 뒤 영상 간 평균한 값이다.\n\n| 방법 | A |\n|---|---:|\n| 균일하게 배치한 프레임 쌍 | 9.6% |\n| 비학습 DINO PELT RBF 원래 후보 | 38.3% |\n| 차분 TCN | 48.4% |\n| MobileNet 벡터 TCN | 52.1% |\n| 차분 + MobileNet 벡터 TCN | 51.5% |\n| 차분 + MobileNet 벡터 MLP | 53.3% |\n| 차분 + DINO 벡터 TCN | 54.3% |\n\n소형 결합 TCN은 RBF보다 +13.2%p였다. 출처 26개 그룹을 재표집한 탐색적 95% 구간은 +2.3~+22.6%p다. 여러 방법을 살핀 개발 자료이므로 확증적 유의성이나 독립 테스트 결과로 해석하지 않는다. 소형 결합을 유일한 최고 모델로 주장하지 않는다. 최종 레시피는 OOF 평가 점수 순위가 아니라 평균 검증 A로 선택했다.\n\n시험한 예산 격자에서 A 50% 이상에 필요한 관측은 소형 결합 TCN 2,253장(0.2fps), 균일 쌍 11,336장(1fps), RBF 점수와 동일 S2는 5,657장(0.5fps)이었다. 각각 80.1%, 60.2% 적은 관측이다. 이 절감률은 시험 격자와 RBF 점수 변환 비교에 한정한다. 원래 RBF와의 핵심 비교는 위 영상별 동일 프레임 수 표다.\n\n반대로 1fps에서는 균일 쌍 A 100%, 소형 결합 TCN 86.8%였다. A 90% 목표에서도 소형 결합은 16,998장으로 균일 쌍 11,336장보다 약 50% 더 필요했다. 현재의 점수 우선 S2가 일부 위치에 관측을 몰고 빈 구간을 남기는 한계다. 예산 전 구간에서 사람 경계를 안정적으로 재현한다는 조건은 아직 충족하지 못했다. 다음 S2 실험에서 점수와 시간 범위 커버리지를 함께 다룰 근거로 남긴다.\n\n## 소형 모델과 속도\n\n| 최종 모델 | 구성 | 실제 파라미터 수 |\n|---|---|---:|\n| 차분 | 두 시드의 차분 TCN head | 39,554 |\n| 소형 | 고정 MobileNetV3-small 특징 인코더 + 두 시드 결합 TCN head | 1,040,610 |\n| 큰 비교군 | 고정 DINOv2-base + 두 시드 결합 TCN head | 86,718,658 |\n\n소형의 인코더와 head 파일 합계는 약 4.31MB다. 전체 41편으로 학습한 실행 가능한 가중치를 저장했다. 이 최종 가중치 자체는 독립 테스트하지 않았으며, 비교 표는 평가 영상을 학습에서 뺀 OOF 모델의 결과다.\n\nRTX 4050 Laptop 6GB에서 216초짜리 로컬 영상 한 번의 소형 CLI 실행은 10.73초였다. 로드 1.76초, 디코딩·파이프 8.47초, 인코더·특징 0.45초, head·선택 0.04초다. 업로드·후속 LLM을 포함하지 않으며 서비스 P95도 아니다. 연산 head만의 밀리초 결과를 전체 처리 속도로 제시하지 않는다. 이 실행에서는 영상 디코딩이 가장 큰 비용이었다.\n\n원영상 CLI와 캐시 특징 추론은 432개 시점의 점수 최대 차이 0, 선택 시각 54개 모두 동일했다. 소형 공유 묶음은 인코더를 포함해 모델 API 없이 실행한다. 현재는 2fps 전체 프레임을 메모리에 일괄 디코딩하는 프로토타입이며 장시간 영상용 스트리밍 처리와 서비스 지연 검증은 후속 범위다.\n\n## 누락과 자료 검증\n\n41편 모두에서 사례 한 개씩의 컨택트 시트를 실제 열어 확인했다. 영상 전체를 새로 사람이 재검수한 것은 아니다. 소형 결합 TCN의 0.25fps 예산에서 `c8d8368ca56c`는 A 0%인 취약 사례다. `1e2f5314482b`의 329.5초 채소 투입과 `4dfe8fdaf17a`의 136초 소스 투입처럼 눈에 띄는 변화도 누락했다. 단순히 라벨이 모호하다는 이유로 설명하지 않는다. 상세 시각과 선택 전후 간격은 [사례 기록](runs/20261020_visual_cases41_v2/assistant_visual_review.md)에 남겼다.\n\n청경채 새 검수본의 11/11 체크를 확인해 포함했다. 과거 미입력 작성자의 0/8 체크 파일은 이력으로 보존하고 학습에서 제외했다. 다른 사람의 동일 영상 참조는 별도 유지하되 같은 출처 폴드에 배치했다. 체크 525개 구간에서 내부 경계는 483개다. 공통 32편은 기존 32개 참조만 따로 집계했다. 체크와 AI 처리 이력을 구분했으며 원본 플래그를 수정하지 않았다.\n\n영상 끝 반올림 때문에 생긴 v1의 가짜 내부 경계 3개를 시작·끝 1ms 제외 규칙으로 정정했다. v2에서는 검증 체크포인트 선택까지 재실행했다. 전체 2fps 격자의 A 상한 100%와 그룹 누수 부재, 선택 프레임 중복·예산을 검산했다. 두 인코더 합계 96개 분할 기록, 17,666개 선택 조건과 218,284개 참조 판정을 독립 재계산했다. 과거 실패 실행·v1·정정 사유는 지우지 않았다.\n\n이번 완료 범위는 S1 학습·비교·실행 모델·실패 분석이다. A 개선이 최종 의미 분할 품질이나 LLM 비용 절감을 보증하지 않는다. 후속 의미 평가에 넘어갈 근거는 확보했으며, 고예산 S2와 독립 신규 영상 평가가 남아 있다. VLM/생성형 API 호출은 0회다.\n",encoding='utf-8')
config=HERE/'config.yaml'
s=config.read_text(encoding='utf-8').replace('20261020_cohort_audit_v1','20261020_cohort_audit_v2').replace('expanded_40_all_current_references','expanded_41_all_current_references').replace('status: feature_acquisition_baselines_and_full_pipeline_running','endpoint_exclusion_tolerance_s: 0.001\nofficial_report: runs/20261020_full41_comparison_v2/report.md\nfinal_model_protocol: runs/20261020_final41_s1_v1/protocol.json\nstatus: completed_s1_development_comparison')
config.write_text(s,encoding='utf-8')
lock=subprocess.run(['uv','pip','freeze','--python',sys.executable],capture_output=True,text=True,check=True)
(HERE/'environment-lock-windows.txt').write_text(lock.stdout,encoding='utf-8')
comparison=HERE/'runs/20261020_full41_comparison_v2'
report=comparison/'report.md'
s=report.read_text(encoding='utf-8').replace('로컬 미커밋·원격 미공유 자료다.','전체 실행은 로컬 미커밋 자료다. 최종 보고서·곡선·소형 실행 묶음을 Jira 첨부로 공유한다.')
if '[판단·실패·모델 실행 설명]' not in s:s+='\n\n[판단·실패·모델 실행 설명](../../CONCLUSION.md) · [실행 방법](../../README.md)\n'
report.write_text(s,encoding='utf-8')
out=HERE/'runs/20261020_release_v1'
out.mkdir(exist_ok=True)
snapshot=out/'final_source_snapshot.zip'
sources=sorted(list(HERE.glob('*.py'))+[HERE/'README.md',HERE/'CONCLUSION.md',HERE/'config.yaml',HERE/'environment-lock-windows.txt'])
with zipfile.ZipFile(snapshot,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sources:z.write(p,p.relative_to(HERE).as_posix())
dump(out/'final_source_manifest.json',{str(p.relative_to(HERE)):sha(p) for p in sources})
rel=HERE.relative_to(ROOT)
paths=[HERE/'predict_video.py',HERE/'score_features.py',HERE/'extract.py',HERE/'train_v2.py',HERE/'run.py',HERE/'README.md',HERE/'CONCLUSION.md',HERE/'environment-lock-windows.txt',HERE/'config.yaml',snapshot,out/'final_source_manifest.json']
for name in ['small_s1.pt','mobilenet_encoder.pt','difference_s1.pt','protocol.json','exported_encoder.json','inference_validation.json']:
    paths.append(HERE/'runs/20261020_final41_s1_v1'/name)
for name in ['report.md','budget_curves.png','budget_curves.svg','curves.json','native_exact_frame_controls.json','paired_cluster_deltas.json','budget_efficiency.json','protocol.json']:
    p=comparison/name
    if p.exists():paths.append(p)
for name in ['20261020_full41_mobile_v2','20261020_full41_dino_v2']:
    paths.append(HERE/'runs'/name/'independent_validation.json')
paths+=[HERE/'runs/20261020_visual_cases41_v2/assistant_visual_review.md',HERE/'runs/endpoint_metric_erratum.json']
bundle=out/'s1_small_41_reviewed_v1.zip'
manifest={str(p.relative_to(ROOT)).replace('\\','/'):{'sha256':sha(p),'bytes':p.stat().st_size} for p in paths}
with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:
    z.writestr('README.md','# 소형 S1 실행 묶음\n\n아래 경로의 README.md에서 실행 방법과 평가 한계를 확인하세요. 압축 해제한 루트에서 실행합니다. Python 의존성·CUDA 런타임과 ffmpeg는 별도 설치 환경을 사용합니다. 모델 가중치는 포함되어 있으며 모델 API가 필요하지 않습니다. 원영상·라벨·캐시 특징·대형 DINO 가중치는 포함하지 않습니다.\n\n'+str(rel).replace('\\','/')+'/README.md\n')
    for p in paths:z.write(p,p.relative_to(ROOT).as_posix())
    z.writestr('SHA256_MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2))
with zipfile.ZipFile(bundle) as z:
    assert all('..' not in Path(n).parts and not n.endswith(('.mp4','.env')) for n in z.namelist())
    for name,m in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==m['sha256']
dump(out/'package_receipt.json',dict(status='passed',archive=str(bundle.relative_to(HERE)),archive_bytes=bundle.stat().st_size,sha256=sha(bundle),files=len(manifest),manifest_hashes_verified=True,raw_video_included=False,label_files_included=False,large_dino_encoder_included=False,paid_calls=0))
# Preserve every other index row byte-for-byte.
index=ROOT/'experiments/index.csv'
old=index.read_bytes();lines=old.splitlines(keepends=True)
key=b'20261020_S15P31E109-91_supervised_observation,'
found=[i for i,line in enumerate(lines) if line.startswith(key)]
assert len(found)==1
i=found[0];previous=lines[i];row=next(csv.reader([previous.decode('utf-8').strip()]))
row[5]='completed'
row[7]=(rel/'runs/20261020_full41_comparison_v2/report.md').as_posix()
row[9]='S15P31E109-91; 41 videos/42 personal references/525 reviewed segments/483 internal boundaries/26 source groups; common32 separate; corrected endpoint v2; 96 group receipts independently checked; native RBF vs small fusion TCN A 38.3 vs 51.5 percent at 2269 exact unique frames; high-budget uniform stronger; final small model exported; no paid API; development-exposed; local uncommitted'
buffer=io.StringIO(newline='');csv.writer(buffer,lineterminator='\r\n' if previous.endswith(b'\r\n') else '\n').writerow(row)
lines[i]=buffer.getvalue().encode('utf-8');new=b''.join(lines)
assert all(a==b for j,(a,b) in enumerate(zip(old.splitlines(keepends=True),new.splitlines(keepends=True))) if j!=i)
index.write_bytes(new)
dump(out/'index_completion_receipt.json',dict(status='passed',old_sha256=hashlib.sha256(old).hexdigest(),new_sha256=sha(index),only_own_row_changed=True))
print(json.dumps(dict(status='packaged',bundle_bytes=bundle.stat().st_size,files=len(manifest))))

