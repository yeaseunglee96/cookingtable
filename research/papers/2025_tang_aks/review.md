# AKS: Adaptive Keyframe Sampling for Long Video Understanding

- 저자: Xi Tang, Jihao Qiu, Lingxi Xie, Yunjie Tian, Jianbin Jiao, Qixiang Ye
- 발표: CVPR 2025 · [원문](https://openaccess.thecvf.com/content/CVPR2025/html/Tang_Adaptive_Keyframe_Sampling_for_Long_Video_Understanding_CVPR_2025_paper.html) · [arXiv 2502.21271](https://arxiv.org/abs/2502.21271) · [코드](https://github.com/ncTimTang/AKS)
- Jira: S15P31E109-97
- 읽은 범위: arXiv HTML 본문(방법·표·부록 알고리즘). 그림과 보충자료 PDF는 보지 않았다.

## 핵심 방법

긴 영상을 MLLM에 넣기 전에 정해진 M장만 고르는 전처리 모듈이다. 고르는 기준은 두 가지를 더한 값이다.

`KS_M(Q, F) = argmax_{|I|=M} Σ s(Q, F_t) + λ·c(I)`

s는 질문과 프레임의 관련도이고, 대상 MLLM이 아니라 더 싼 BLIP 이미지-텍스트 매칭으로 계산한다. c는 시간 범위를 얼마나 고르게 덮는지를 나타낸다. 타임라인을 반씩 나눴을 때 양쪽 프레임 수 차이에 벌점을 준다.

실제로는 λ를 튜닝하지 않고 "판단 후 분할(judge-and-split)" 알고리즘으로 근사한다. 구간마다 전체 평균 점수 s_all과 상위 점수 평균 s_top의 차이를 보고, 차이가 임계값 s_thr 이상이면 그 구간에서 점수 높은 프레임을 바로 고른다. 차이가 작으면, 즉 구간 안에 두드러진 프레임이 없으면 구간을 반으로 나눠 할당량을 나누고 다시 판단한다. 깊이는 log₂M 이하다.

## 입력과 결과

1fps 후보에서 32장 또는 64장을 고른다. 후보를 0.25fps까지 성기게 해도 균일보다 낫다고 보고한다.

| LLaVA-Video-7B | LongVideoBench | Video-MME |
|---|---:|---:|
| 균일 | 58.9 | 64.4 |
| 점수 상위 K | 62.4 | 63.7 |
| AKS (ADA) | 62.7 | 65.3 |

점수 상위 K만 고르면 Video-MME에서 오히려 균일보다 떨어진다. 관련도만 따라가면 비슷한 프레임이 몰리기 때문이고, 그래서 범위 항이 필요하다는 것이 논문의 주장이다.

## 한계

- 별도 한계 절은 없다. 본문에서 읽히는 한계는 이렇다. s_thr와 깊이가 벤치마크마다 다르게 최적이다. 관련도 모델 선택(BLIP, CLIP)도 데이터셋에 따라 갈린다.
- 질문이 주어지는 QA 과제다. 우리 S2처럼 질문 없이 모든 상태 변화를 찾는 경우에는 관련도 자리에 다른 점수를 넣어야 한다.

## S2 적용 후보

판단 후 분할은 우리 적응형 이분 탐색과 모양이 같다. 다른 점은 분할 여부를 VLM 판독 결과가 아니라 싼 점수의 대비(s_top − s_all)로 정한다는 것이다. 관련도 자리에 S1 변화 점수나 임베딩 변화량을 넣으면, VLM 호출 없이 한 번에 프레임 배치를 끝낼 수 있다. 기존 제안의 약점인 3~4라운드 순차 호출을 없애는 대안이다. 오라클 시뮬레이터에 S1 점수 기반 ADA를 추가해, 같은 분당 프레임에서 기존 권고와 비교해 볼 만하다.
