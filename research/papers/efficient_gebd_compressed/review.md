# 경량 GEBD와 디코딩 비용 · 검토

Jira: S15P31E109-101 · 2026-10-20 · 모델 재현 없음.

## EfficientGEBD

Ziwei Zheng, Zechuan Zhang, Yulin Wang, Shiji Song, Gao Huang, Le Yang, *Rethinking the Architecture Design for Efficient Generic Event Boundary Detection*, ACM MM 2024. [원문](https://arxiv.org/html/2407.12622v1) · [공식 코드](https://github.com/Ziwei-Zheng/EfficientGEBD).

읽은 범위:2절 학습 설정·모듈 비교·시간 특징,3.1~3.2 평가, 공식 README. 가우시안으로 완만하게 만든 정답과 단순한 시간 모델의 조합을 사용하며, 이미지 인코더를 무조건 키우는 접근을 재검토한다. 원문 속도는 RTX4090의 배치·혼합정밀도 설정으로 측정됐다.

우리에게는 soft target 대조 실험과 작은 인코더의 시간 특징 개선이 먼저다. 원문의 sigma=1은 샘플 단위다. 우리2fps에서 초 단위 폭을 명시하고 바꿔야 하며 원문 속도를 노트북 전체 처리 시간으로 가져올 수 없다. 제안 적용 전일 뿐 우리 개선 실측은 없다.

## LCVSL

Libo Zhang, Xin Gu, Congcong Li, Tiejian Luo, Heng Fan, *Local Compressed Video Stream Learning for Generic Event Boundary Detection*, IJCV 2024(사전공개2023). [원문](https://arxiv.org/pdf/2309.15431) · [공식 코드](https://github.com/GX77/LCVSL).

확인 범위: 초록·공식 README에 기술된 압축영역 입력과 가우시안 주석 전처리. 추가 PDF 본문 추출이 실패하여 세부 모듈·표·부록 전체를 검토했다고 주장하지 않는다. RGB뿐 아니라 압축 영상의 움직임 벡터·잔차·GOP 구조를 사용한다.

우리의 큰 디코딩 비용을 줄일 장기 후보지만 코덱·GOP·추출 도구·운영 환경에 의존한다. 단순히 FPS 필터를 낮추면 원영상 디코딩도 비례해 줄어든다고 가정하지 않는다. 첫 비교는 기존 CPU 파이프 대 GPU 디코드·전처리 중첩으로 좁히고 입력 시각·색·리사이즈 차이를 검산한다.

## 보조 근거와 우선순위

[NVIDIA 공식 디코더 문서](https://docs.nvidia.com/video-technologies/pynvvideocodec/pynvc-api-reference/decoder.html)는 GPU 메모리 출력과 스레드 디코딩을 제공한다. 하드웨어·코덱·드라이버 호환 및 실제 전체 지연은 이 노트북에서 측정해야 한다. 공식 문서의 지연 표현을 전체 영상의 무료·즉시 디코딩으로 해석하지 않는다.

[TSM, Lin·Gan·Han, ICCV2019](https://openaccess.thecvf.com/content_ICCV_2019/html/Lin_TSM_Temporal_Shift_Module_for_Efficient_Video_Understanding_ICCV_2019_paper.html)는 가벼운 시간 혼합의 참고다. 인코더 안에 시간 연산을 넣는 변경은 특징을 재추출·재학습해야 하며 데이터 이동 비용도 확인한다.

판단: soft target·시간 특징은 우선 검증, 압축영역 모델 전환은 후순위, 디코딩 파이프 측정은 독립 우선순위.

