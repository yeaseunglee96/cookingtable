GELU와 TCN 기초 개념 설명
2026-10-21 / S15P31E109-118 / 로컬 미커밋·미공유 산출물

이미지 바로 보기
C:\Users\SSAFY\Desktop\robotable_hj_workspace\S15P31E109\docs\visualizations\20261021_gelu_explained\gelu_explained.png
C:\Users\SSAFY\Desktop\robotable_hj_workspace\S15P31E109\docs\visualizations\20261021_gelu_explained\gelu_explained.svg

PNG: 2560×1840. preview.png: 1280×920.
SVG: 확대 가능한 벡터, Pretendard 글자를 경로로 변환해 글꼴 설치 없이 표시.
render.py: 재생성 원본. fonts/: Pretendard 및 OFL 라이선스.
gelu_values.csv: 그래프 아래 수치표의 원래 계산값.
재생성: python docs/visualizations/20261021_gelu_explained/render.py
필요 패키지: matplotlib, numpy, Pillow. 모델 추론/학습 없음.

GELU 읽는 법
1. 왼쪽: Φ(x)는 표준정규분포의 누적분포함수다. 입력 숫자에 따라 0~1 비율을 만든다.
2. 오른쪽: 입력 x에 Φ(x)를 곱한 GELU(x)를 그렸다. x=1이면 약 0.8413,
   x=-1이면 약 -0.1587이다. 실제 연산은 확률적으로 통과시키는 추첨이 아니다.
3. ReLU와 달리 작은 음수가 남을 수 있다. 음수 전체가 단순 단조 증가하는 곡선은 아니다.
4. GELU는 각 숫자에 독립 적용되며 채널/시간 차원을 바꾸지 않는다.
   함수 자체의 학습 파라미터는 없다. 역전파에서는 그 미분을 통해 Conv 가중치로
   기울기가 전달된다. 그래프는 tanh 근사 대신 math.erf의 정확 정의를 사용했다.

L2 벡터 길이
[3,4]는 원점에서 가로3, 세로4 떨어진 점으로 향하는 벡터다.
원점과 점 사이 직선 길이는 피타고라스 정리에 따라 sqrt(3²+4²)=5다.
[6,8]의 길이는 sqrt(6²+8²)=10이다. '숫자가 몇 개냐'는 차원(여기서는2)이고
'벡터 길이'는 원점으로부터의 거리다. 두 개념은 다르다.
L2 정규화는 벡터를 자기 길이로 나눈다. 두 예는 모두 [0.6,0.8]이 된다.
벡터 방향을 보존하고 전체 크기를 제거한다. 각 성분의 상대 패턴이 남는다.
768차원도 sqrt(각 성분 제곱의 합)으로 같은 방식으로 계산한다.
0벡터는 방향이 없으며 실제 구현은 작은 epsilon 등으로 0 나눗셈을 피한다.

잔차 연결
현재 구현: h_next = h + GELU(Conv1D(h)).
Conv 경로가 기존 표현을 어떻게 보정할지를 학습하고 원래 h는 우회 경로로 더한다.
예: h=[2,3], 보정=[0.1,-0.2]이면 출력=[2.1,2.8].
'잔차'는 이 추가 보정 항을 뜻하며, 정답과 예측의 오차를 직접 더한다는 뜻이 아니다.
입력과 보정의 shape가 같아야 덧셈 가능; 이번 구현은 32채널과 시간 길이를 유지한다.

kernel과 dilation
kernel_size=3: 한 층이 직접 참조하는 시간 위치의 개수. 각 위치의 모든 입력 채널을 사용.
dilation=d: 참조 위치 사이 간격. symmetric padding, kernel3이면 [t-d,t,t+d].
  d=1 → t-1,t,t+1
  d=2 → t-2,t,t+2
  d=4 → t-4,t,t+4
세 층이라는 것과 kernel3은 독립 설정이다. dilation 값이 3개여서 kernel3이 된 게 아니다.
층을 쌓아 이전 층의 문맥이 누적되어 원래 입력에 대한 범위가 ±1 → ±3 → ±7로 커진다.

근거
GELU 원 논문: Hendrycks & Gimpel, Gaussian Error Linear Units (GELUs)
https://arxiv.org/abs/1606.08415
PyTorch 공식 정의:
https://docs.pytorch.org/docs/2.14/generated/torch.nn.GELU.html
이번 TCN 실제 구조:
experiments/boundary_detection/20261021_S15P31E109-109_gemma_mobile_tcn/run.py 의 Head

검증
정확 정의로 수치 계산, PNG preview 직접 열어 한글/그래프/주석/수치표의 잘림 및 겹침 확인.
Pretendard 적용, SVG 글자 경로화. 기존 라벨/모델/실험/다른 세션 경로 변경 없음.
