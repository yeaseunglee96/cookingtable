
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Build the analysis overview from measured timings and the draft vocabulary."""

import json
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
OUT = ROOT / "docs/analysis/project_analysis"


def main():
    summary = json.loads((ROOT / "experiments/preprocessing/gpu_resident_diff/summary.json").read_text(encoding="utf-8"))
    rows = summary["aggregate"]
    cpu, hybrid, resident = [row["median_elapsed_s"] for row in rows]
    template = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>자동 라벨링: 성능·디테일·스키마 분석</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#fff;color:#242a2d;font:16px/1.7 system-ui,sans-serif;letter-spacing:0}main{max-width:1120px;margin:auto;padding:28px}h1{font-size:27px;line-height:1.35}h2{font-size:22px;margin:28px 0 12px}h3{font-size:18px}p{max-width:970px}a{color:#086953}nav{display:flex;gap:12px 20px;flex-wrap:wrap}section{padding-bottom:24px;border-bottom:1px solid #d8dfe3}.muted{color:#5c666e}.notice{border-left:4px solid #ad5133;padding:2px 0 2px 16px}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:11px;text-align:left;vertical-align:top;border-bottom:1px solid #d8dfe3}th{background:#edf3f1}code{font:13px Consolas,monospace;overflow-wrap:anywhere}img{display:block;max-width:100%;height:auto}figure{margin:20px 0}figcaption{font-size:14px;color:#59656b}.pipeline{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px;margin:24px 0}.stage{padding:8px 0;border-top:4px solid #238270}.stage:nth-child(2){border-color:#a97a30}.stage:nth-child(3){border-color:#737392}.stage:nth-child(4){border-color:#496d80}.stage strong{display:block;font-size:17px}.stage small{display:block;color:#586369;font-size:14px}.sizes{display:grid;gap:8px;margin:20px 0}.size{display:grid;grid-template-columns:115px minmax(0,1fr);gap:10px;align-items:center}.track{height:30px;background:#eff2f3}.fill{height:100%;background:#468879;min-width:4px}.relationship{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px;margin:20px 0}.entity{padding:12px 0;border-top:3px solid #618774;font-size:14px}.entity b{display:block;font-size:16px}.entity:nth-child(3){border-color:#a37845}.steps{padding-left:24px}.steps li{padding:8px 0}.status{font-weight:600}.question{border-top:1px solid #d8dfe3;padding-top:12px}@media(max-width:700px){main{padding:16px}h1{font-size:23px}.pipeline{grid-template-columns:repeat(2,minmax(0,1fr))}.relationship{grid-template-columns:1fr}.entity{padding:8px 0}table{min-width:660px}.size{grid-template-columns:100px minmax(0,1fr)}}
</style></head><body><main>
<h1>자동 라벨링: 성능·디테일·스키마 분석</h1>
<p class="muted">2026-10-11 · RTX 5060 Laptop 실측 + 3개 백그라운드 분석 보고서. 측정 결과와 설계 제안을 구분한다.</p>
<nav><a href="#goal">최종 목표</a><a href="#resolution">축소 위험</a><a href="#gpu">GPU 실측</a><a href="#schema">태그·근거</a><a href="#evaluation">검증 순서</a><a href="#reports">상세 보고서</a></nav>
<section id="goal"><h2>목표는 빠른 전처리가 아니라, 믿고 수정할 수 있는 자동 라벨</h2>
<p><strong>축소의 품질 영향이 작다는 결론을 낼 근거는 아직 없다.</strong> 320×180은 속도 실험의 임시 조건이다. GPU·CPU가 같은 차분 점수를 만드는지 검증했지만, 작은 재료 투입을 똑같이 잡는지는 아직 검증하지 않았다.</p>
<div class="pipeline" role="img" aria-label="저비용 후보 탐색, 원본과 ROI 확인, 근거를 연결한 라벨 초안, 독립 사람 정답 비교 순서">
<div class="stage"><strong>1. 후보 탐색</strong><small>차분·색분포<br>중간 지표: 놓친 사건, 판독량</small></div>
<div class="stage"><strong>2. 원본/ROI 확인</strong><small>작은 물체·짧은 동작<br>후보 밖 주기적 확인도 유지</small></div>
<div class="stage"><strong>3. 라벨 초안</strong><small>사전 ID + 시간 구간<br>관찰 근거 + 판단 요약</small></div>
<div class="stage"><strong>4. 최종 검증</strong><small>독립 사람 정답과 비교<br>누락·오탐·경계·수정 시간</small></div>
</div>
<p class="notice">현재 공개 영상 10개, 약 32.25분은 개발 자료다. 일부를 이미 보고 방법을 조정했으므로 블라인드 평가로 사용할 수 없다. 완성된 VLM 라벨과 독립 사람 정답이 아직 없어 <strong>최종 자동 라벨링 정확도는 미측정</strong>이다.</p>
<div class="scroll"><table><thead><tr><th>지금 확인됨</th><th>아직 확인 안 됨</th><th>회사와 정할 것</th></tr></thead><tbody><tr><td>전처리 실제 시간, 동일 Y 입력의 차분값 일치, 데이터 전송량</td><td>작은 투입 보존, 라벨 정확도, 실제 VLM 비용, 사람 수정 시간</td><td>라벨 사용처, 필수 속성, 설명 요구, 시간 허용 오차, 누락의 업무 비용</td></tr></tbody></table></div>
</section>
<section id="resolution"><h2>어디서 디테일이 사라질 수 있나</h2>
<div class="sizes" role="img" aria-label="1280×720 원본의 픽셀 수를 100%로 볼 때 640×360은25%,320×180은6.25%">
<div class="size"><b>1280×720</b><div class="track"><div class="fill" style="width:100%"></div></div></div>
<div class="size"><b>640×360</b><div class="track"><div class="fill" style="width:25%;background:#947c4a"></div></div></div>
<div class="size"><b>320×180</b><div class="track"><div class="fill" style="width:6.25%;background:#78768e"></div></div></div>
</div><p class="muted">픽셀 수 100% / 25% / 6.25%. 정보 보존율이나 라벨 정확도라는 뜻은 아니다.</p>
<div class="scroll"><table><thead><tr><th>손실·변형 요인</th><th>위험</th><th>현재 해석</th></tr></thead><tbody>
<tr><td>축소 / 4칸마다 픽셀 선택</td><td>작은 조각의 윤곽·색·대비 약화. 단순 픽셀 선택은 작은 물체를 아예 건너뛸 수 있음.</td><td>이전 BGR 실험은 bilinear 축소. 새 GPU 실험은 Y[::4,::4]. 서로 다른 조건.</td></tr>
<tr><td>GaussianBlur 5×5</td><td>잡음과 함께 작은 윤곽도 평활화.</td><td>이전 grayscale 경로에만 적용. 작은 양의 변화의 전체 평균이 항상 감소하는 것은 아님.</td></tr>
<tr><td>전체 화면 평균 / 색 히스토그램</td><td>작은 변화가 넓은 화면에 희석. 히스토그램은 물체 위치·모양을 보존하지 않음.</td><td>ROI·타일별 신호와 원본 확인을 함께 비교해야 함. 기존 중앙 ROI는 실제 팬 마스크가 아님.</td></tr>
<tr><td>2fps / 상위 K / 6초 최소 간격</td><td>짧은 사건을 시간상 건너뛰거나 가까운 경계 둘을 하나로 압축.</td><td>해상도와 별개 원인. 축소 탓으로 한꺼번에 결론 내리지 않음.</td></tr>
</tbody></table></div>
<p>기존 FC06 약 22~24초의 작은 투입 초안은 중앙 색분포 3개/분 설정에서 시작 근처 후보가 없었다. <strong>누락 사례는 있으나 원인이 축소라고 입증된 것은 아니다.</strong> 이 사례와 더 많은 짧은 동작을 원본으로 검토해야 한다.</p>
<p>제안: 전체 저해상도 신호는 싼 후보 탐색에 쓰고, 팬 ROI는 <strong>원본에서 먼저 잘라</strong> 더 높은 디테일을 유지한다. 라벨 판독은 원본/ROI를 이용하고 후보가 없는 구간도 주기적으로 확인한다. 이 구조 자체도 최종 recall로 검증한다. <a href="resolution_quality.html">해상도·디테일 상세 분석</a></p>
</section>
<section id="gpu"><h2>프레임을 GPU에 둔 실측 결과</h2>
<p>같은 공개 영상 10개 전체를 순차 해독하고 2fps로 3,870장을 선택했다. 모드마다 3회 반복한 전체 처리 시간 중앙값이다. 320×180 Y 밝기, 차분 + 평균만 비교했다.</p>
<div class="scroll"><table><thead><tr><th>경로</th><th>전체 처리 시간</th><th>GPU→CPU 이미지</th><th>차분값 최대 오차</th></tr></thead><tbody>
<tr><td>CPU 해독 + OpenCV 차분·평균</td><td>__CPU__초</td><td>해당 없음</td><td>기준</td></tr>
<tr><td>NVDEC 해독 → 이미지 다운로드 → CPU 차분·평균</td><td>__HYBRID__초</td><td>222.91 MB</td><td>0</td></tr>
<tr><td>NVDEC → GPU 차분·평균 → 숫자만 다운로드</td><td>__RESIDENT__초</td><td>0장, 점수만 15,440 bytes</td><td>2.48×10⁻⁸ 이하</td></tr>
</tbody></table></div>
<figure><img src="../../../experiments/preprocessing/gpu_resident_diff/timings.png" alt="CPU18.54초,NVDEC와CPU차분12.57초,GPU유지11.75초"><figcaption>원본 32.25분을 처리한 시간. 중앙값이며 반복 변동과 초기화 제외 조건은 상세 보고서에 기록.</figcaption></figure>
<p>CPU 대비 <strong>__SPEEDUP__배, 처리 시간 __REDUCTION__% 감소</strong>. 동일 NVDEC에서 차분·평균까지 GPU에 유지한 추가 감소는 <strong>__EXTRA__%</strong>다. 세 번뿐이고 두 GPU 경로의 반복 범위가 겹쳐, 작은 차이가 안정적인지 더 반복해야 한다.</p>
<p>작은 이미지를 한 장씩 처리하면 GPU 호출 비용 때문에 오히려 느렸다. 미리 메모리에 둔 같은 영상에서 CPU 0.00659ms/비교, GPU 한 장씩 0.07765ms, GPU 32장 묶음 0.00389ms였다. <strong>GPU라는 이름보다 전송 제거와 배치 크기가 중요하다.</strong></p>
<p class="notice">설치된 OpenCV는 CUDA 빌드가 아니다. GPU 연산은 PyTorch CUDA로 실행했으며 신경망 추론은 아니다. 새 측정은 HSV·GaussianBlur가 없는 Y 밝기 실험이므로 이전 전체 전처리 벤치마크와 직접 섞지 않는다. CUDA 일회 초기화 2.59초 제외, 반복 파일 캐시 조건. 32개 샘플 배치는 최대 약 16초 영상 범위를 묶는 오프라인 처리이며 실시간 응답 지연을 입증하지 않는다.</p>
<p><a href="../../../experiments/preprocessing/gpu_resident_diff/report.html">90회 전체 영상 + 20회 메모리 연산 실측 보고서</a> · <a href="../../../experiments/preprocessing/gpu_resident_diff/summary.json">실측 원자료</a> · <a href="../../../experiments/preprocessing/preprocessing_benchmark/report.html">이전 HSV 포함 전처리 비교</a></p>
</section>
<section><h2>OpenCV 네 연산의 역할</h2>
<div class="scroll"><table><thead><tr><th>연산</th><th>입력 → 출력</th><th>알 수 있는 것 / 없는 것</th></tr></thead><tbody>
<tr><td><code>absdiff</code></td><td>두 프레임 → 픽셀별 절대 차이 이미지</td><td>어디가 얼마나 변했는가. 투입인지 손 움직임인지는 모름.</td></tr>
<tr><td><code>GaussianBlur</code></td><td>프레임 → 가우시안 가중 평활화 이미지</td><td>작은 잡음 감소. 작은 물체 윤곽도 약해질 수 있음.</td></tr>
<tr><td><code>calcHist</code></td><td>색 채널 값 → 구간별 빈도 배열</td><td>색 구성의 비율. 물체 이름·위치·모양은 모름.</td></tr>
<tr><td><code>compareHist</code></td><td>두 히스토그램 → 선택한 척도의 유사도/거리 숫자</td><td>색 구성이 얼마나 바뀌었는가. 현재는 Bhattacharyya 거리, 같으면 0.</td></tr>
</tbody></table></div>
<p>이 네 연산은 후보 탐색용 관측 도구다. 의미 라벨을 직접 증명하지 않는다. <a href="opencv_operations.html">백그라운드 작성 보고서: 공식·숫자 예시·슬라이더·GPU 제약</a>. 상세 보고서에 공식 OpenCV 문서와 4.11 소스 근거를 연결했다.</p>
</section>
<section id="schema"><h2>사전은 5개 초안, 속성과 판정 근거는 별도</h2>
<p><strong>재료 투입 / 젓기·혼합 / 배출 / 조작 없음 / 판단 불가</strong>로 시작한다. 회사 확정안은 아니다. 팬 이동 1개와 기포·증기 같은 흐림·갈색 변화 3개는 선택 확장으로 두고, 필요성과 사람 간 구별 가능성을 먼저 확인한다.</p>
<p>저장 키는 고정 ID, 한국어·영어는 표시 이름, 별칭은 정규화용이다. 각 태그에 포함·제외·시작·끝 규칙과 버전을 둔다. 재료명·수량·온도·익음은 속성으로 분리하고 증거 없으면 <code>unknown + null</code>이다. “볶기” 같은 복합 표현을 무조건 젓기로 치환하지 않는다.</p>
<p>지속 행동 <code>segment</code>, 짧은 사건 <code>event</code>, 보이는 상태 <code>state</code>를 분리하고 겹침을 허용한다. 같은 사실을 사건과 구간으로 둘 다 나타내면 <code>fact_id</code>로 연결하며 최종 평가에서 두 번 세지 않는다.</p>
<h3>태그는 어떻게 붙이나</h3>
<p>제안하는 태깅 절차는 <strong>후보 전후 원본/ROI 샘플 + 버전 고정 사전 → VLM 구조화 초안 → 형태·참조·시각 검증 → 근거 확인과 사람 검토</strong>다. 모델에는 허용 ID, 포함·제외 조건, 경계 규칙, 판단 불가 규칙을 함께 준다. 출력에는 사용한 sample ID와 관찰을 연결한다. 차분 점수가 높다는 이유만으로 재료 투입을 확정하지 않고, 관찰 불충분·가림·규칙 충돌이면 unknown 또는 needs_review로 보낸다. 이 절차의 VLM 호출·자동 승인은 아직 구현하지 않았다.</p>
<div class="relationship" role="img" aria-label="원본에서 프레임 근거, 관찰, 라벨, 사람 검토까지 ID로 연결되는 논리 관계. 그래프DB를 의미하지 않음">
<div class="entity"><b>원본 → 샘플</b>영상 ID·시각<br>원본 좌표 ROI<br>축소 방법</div>
<div class="entity"><b>샘플 → 관찰</b>보인 변화<br>측정 수치<br>관측 출처</div>
<div class="entity"><b>관찰 → 라벨</b>사전 ID·버전<br>불확실 시간 범위<br>짧은 판단 요약</div>
<div class="entity"><b>라벨 → 검토</b>승인·수정·거절<br>수정 전후<br>사람 소요 시간</div>
<div class="entity"><b>실행 기록</b>모델·프롬프트<br>입력·설정·코드<br>모든 결과와 연결</div>
</div>
<p><strong>추론 이유가 필요하다고 그래프 DB가 필수는 아니다.</strong> 필요한 것은 확인 가능한 관찰·시간·프레임/ROI 링크와 짧은 판단 요약이다. 모델 내부 사고 기록을 요구하는 설계와 구분한다. 판단 요약도 실제 내부 원인을 입증하는 기록으로 취급하지 않고 관찰 근거와 별도로 검토한다. 회사가 어떤 수준의 설명을 요구하는지는 아직 확인되지 않았다.</p>
<p><strong>DB 설계 방향 업데이트: PostgreSQL을 중심 DB로 둔다.</strong> 사용자와 논의한 방향이며 DB 설치·마이그레이션을 완료했다는 뜻은 아니다. 핵심 식별자와 관계는 테이블·외래키로, 가변 속성은 JSONB로 저장한다. 모든 데이터를 하나의 JSONB 문서에 넣지는 않는다. <a href="https://www.postgresql.org/docs/current/datatype-json.html">PostgreSQL JSONB</a>, <a href="https://www.postgresql.org/docs/current/ddl-constraints.html">관계 제약</a></p>
<div class="scroll"><table><thead><tr><th>데이터</th><th>저장 위치</th><th>역할</th></tr></thead><tbody><tr><td>영상·원본 프레임·ROI 이미지</td><td>로컬 파일 또는 객체 스토리지</td><td>DB에는 URI·해시·시각·크기 등 메타데이터와 관계만 저장</td></tr><tr><td>영상·사전 버전·실행·샘플·관찰·라벨·근거 연결·검토·정답 세트</td><td>PostgreSQL 관계형 테이블</td><td>ID·시간·태그·버전·검토 상태를 조회하고 관계 무결성 유지</td></tr><tr><td>가변 재료 속성·모델 설정·구조화 응답</td><td>JSONB 컬럼</td><td>형태가 다른 부가 정보를 저장하고 필요한 조건에 색인 추가</td></tr><tr><td>외부 시스템과 공유할 의미·관계 문서</td><td>필요할 때 JSON-LD 내보내기</td><td>교환 표현이며 PostgreSQL과 대체 관계가 아님. 그래프 추론은 별도 처리</td></tr></tbody></table></div>
<p><a href="label_schema.html">태그·DB·평가 상세 보고서</a> · <a href="label_schema.example.json">기존 FC06 초안을 옮긴 JSON 예시</a> · <a href="label_schema.schema.json">JSON Schema</a> · <a href="vocab_proposal.json">버전 있는 언어 사전</a></p>
</section>
<section id="evaluation"><h2>다음 실험: 같은 정답으로 품질과 비용을 함께 비교</h2>
<ol class="steps">
<li><strong>사전 규칙 고정.</strong> 태그·경계·반복 투입 묶기·가림 처리 규칙을 두 사람과 작은 원본 표본에서 맞춘 뒤 버전을 고정한다.</li>
<li><strong>독립 사람 정답.</strong> 자동 초안 없이 원본 전체를 두 사람이 각각 라벨링한다. 불일치는 조정하고 경계 불확실성을 보존한다. 이미 확인한 10개는 개발용, 새로운 제작자/촬영 세션 영상은 평가용으로 분리한다.</li>
<li><strong>해상도만 바꾼 비교.</strong> 같은 입력 시각·팬 ROI·후보 예산·사전·모델·프롬프트에서 320/640/1280 및 원본 ROI를 비교한다. 샘플링 밀도·블러·축소 보간·후보 K는 별도 요인으로 바꾼다.</li>
<li><strong>고정 후보 시험 + 전체 파이프라인 시험.</strong> 고정 후보 시험은 판독 해상도의 의미 손실을 본다. 전체 시험은 해상도별 후보 탐색까지 바꿔 짧은 사건이 실제로 누락되는지 본다.</li>
<li><strong>품질·시간·실제 비용을 보고.</strong> 최종 품질 허용 손실은 사람 간 차이와 회사 실패 비용을 보고 정한다. 속도만으로 통과 처리하지 않는다.</li>
</ol>
<div class="scroll"><table><thead><tr><th>계층</th><th>반드시 함께 볼 지표</th><th>오해 방지</th></tr></thead><tbody>
<tr><td>후보 탐색</td><td>사건 recall, 후보 precision, 판독 프레임 수, 후보 밖 누락</td><td>프레임 감소율은 최종 정확도·실제 비용 절감이 아님.</td></tr>
<tr><td>최종 사건·구간</td><td>태그별 precision/recall/F1, 구간 겹침, 누락 수, unknown/기권 비율</td><td>unknown 증가로 쉬운 사례만 맞춘 정확도를 숨기지 않음.</td></tr>
<tr><td>시간 경계</td><td>±1/3/5초의 일대일 매칭 점수, 맞춘 경계 오차 + 놓친 경계 수</td><td>허용 시간은 임시 비교 기준. 잘린 경계와 불확실 범위 처리 규칙을 먼저 고정.</td></tr>
<tr><td>근거 설명</td><td>링크 유효율, 관찰 사실성, 라벨을 실제 지지하는지 사람 검토</td><td>설명이 유창하거나 링크가 존재한다고 정답은 아님.</td></tr>
<tr><td>업무 비용</td><td>수작업 대비 수정 active_seconds, 추가·삭제·수정 비율, 실제 VLM 토큰·호출 비용</td><td>순서·학습 효과를 줄이도록 영상/사람 배정을 교차하고 품질을 같이 유지.</td></tr>
</tbody></table></div>
<p class="question"><strong>회사 확인 항목:</strong> 로봇 동작 생성용인지 검색/검토용인지, 재료 상세 분류가 필수인지, 반복 투입은 몇 사건인지, 무엇을 “이유”로 요구하는지, 놓침과 오탐 중 어떤 실패가 더 비싼지. 답이 없어도 원본 근거·초안 사전·독립 정답 준비는 시작할 수 있다.</p>
</section>
<section id="reports"><h2>보고서와 재현 자료</h2>
<p><a href="opencv_operations.html">1. OpenCV 연산 설명·상호작용 시각화</a><br><a href="resolution_quality.html">2. 축소·시간 선택·작은 디테일 분석</a><br><a href="label_schema.html">3. 태그 사전·스키마·근거·저장 방식</a><br><a href="../../../experiments/preprocessing/gpu_resident_diff/report.html">4. GPU 유지 차분·평균 실측</a></p>
<p class="muted">실측 재현: experiments/archive/legacy/scripts/benchmark_gpu_resident_diff.py, tests/legacy/check_gpu_resident_diff.py. 종합 보고서 재생성: tools/reports/build_project_analysis.py. 형태·참조 검증: tests/legacy/check_project_analysis.py. 데스크톱/모바일 렌더 검증: docs/analysis/project_analysis/verify_reports.cjs.</p>
<p class="muted">공식 근거: <a href="https://docs.opencv.org/4.11.0/d4/d86/group__imgproc__filter.html">OpenCV GaussianBlur</a>, <a href="https://docs.nvidia.com/video-technologies/pynvvideocodec/pynvc-api-prog-guide/using_pynvvideocodec_apis.html">NVIDIA GPU 메모리·DLPack</a>. 각 상세 보고서에 추가 출처를 수록했다.</p>
</section></main></body></html>"""
    replacements = {
        "__CPU__": f"{cpu:.2f}", "__HYBRID__": f"{hybrid:.2f}",
        "__RESIDENT__": f"{resident:.2f}", "__SPEEDUP__": f"{cpu/resident:.2f}",
        "__REDUCTION__": f"{(1-resident/cpu)*100:.1f}",
        "__EXTRA__": f"{(1-resident/hybrid)*100:.1f}",
    }
    for token, value in replacements.items():
        template = template.replace(token, value)
    (OUT / "report.html").write_text(template, encoding="utf-8")
    print(f"Built {OUT / 'report.html'}")


if __name__ == "__main__":
    main()
