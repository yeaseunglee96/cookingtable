# BOLT: Boost Large Vision-Language Model Without Training for Long-form Video Understanding

- 저자: Shuming Liu, Chen Zhao, Tianqi Xu, Bernard Ghanem (KAUST)
- 발표: CVPR 2025 · [원문](https://openaccess.thecvf.com/content/CVPR2025/html/Liu_BOLT_Boost_Large_Vision-Language_Model_Without_Training_for_Long-form_Video_CVPR_2025_paper.html) · [arXiv 2503.21483](https://arxiv.org/abs/2503.21483) · [코드](https://github.com/sming256/BOLT)
- Jira: S15P31E109-97
- 읽은 범위: arXiv HTML v1 본문과 부록 표

## 핵심 방법

학습 없이 VLM에 넣을 N장을 고르는 방법 세 가지를 비교한다. 1fps 후보마다 CLIP-L/14로 질문과의 코사인 유사도 s를 구한 뒤 다음 중 하나로 고른다.

- 상위 K: 점수가 높은 K장. 비슷한 프레임이 몰린다.
- watershed: 점수를 이동평균한 뒤 평균보다 높은 봉우리 구간에서 대표 프레임을 뽑는다.
- inverse transform sampling (ITS): 점수를 0~1로 정규화하고 α제곱한 값을 확률처럼 누적해 CDF를 만든 다음, CDF를 N등분하는 지점의 프레임을 고른다. 점수가 높은 곳에 더 많이 뽑히지만 낮은 곳도 확률이 0이 아니다. α가 작으면 균일에 가깝고, 크면 관련 구간에 몰린다. 논문은 α 2.5~3을 썼고 2~3.5가 무난하다고 한다.

## 결과

LLaVA-OneVision-7B, 8장 기준 균일에서 ITS로 바꿨을 때 Video-MME는 53.8에서 56.1, MLVU는 58.9에서 63.4로 올랐다. NextQA는 77.4로 그대로였다. 프레임이 32장으로 늘면 차이가 줄어든다(Video-MME 58.5→59.9). 같은 16장에서 비교하면 상위 K 57.10, watershed 57.23, ITS 57.78로 ITS가 가장 낫다. 추가 비용은 대부분 CLIP 인코딩이고, 샘플당 1.32초에서 2.53초로 늘었다.

## 한계

저자들이 밝힌 한계는 질문-프레임 유사도가 실제로 답에 필요한 프레임을 반영하지 못할 수 있다는 점이다. 추론이 필요한 질문일수록 그렇다. Video-MME 원본처럼 시간 추론이 덜 필요한 데이터에서는 균일과 무작위의 차이도 작았다.

## S2 적용 후보

ITS는 명세서식 "S1 후보 주변 조밀, 그 외 성기게"를 하나의 손잡이(α)로 연속화한 형태다. 관련도 자리에 S1 변화 점수를 넣으면 다음처럼 된다.

- α = 0이면 균일이다. 주말 벤치 S2와 오라클 시뮬레이션에서 꽤 강했던 기준선이다.
- α가 크면 S1 후보 주변에 몰린다. S1이 경계의 30%를 5초 밖에서 놓친다는 오라클 결과를 생각하면, α가 너무 크면 손해를 본다.

VLM 호출 한 번으로 끝나서 순차 라운드가 필요 없다. 오라클 시뮬레이터에 α 0~3 격자를 추가하고, 바닥 간격을 함께 둔 변형과 비교하는 것이 첫 실험 후보다.
