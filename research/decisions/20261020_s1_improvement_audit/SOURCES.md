# 조사 출처와 확인 범위

접근일2026-10-20 · Jira S15P31E109-101. 원문 주장·공식 구현 설명과 우리 제안·진단 수치를 구분한다. 논문 PDF를 팀 Git에 새로 복제하거나 모델을 설치하지 않았다.

| 출처 | 확인 범위 | 검토 기록 |
|---|---|---|
| [Shou 외, GEBD, ICCV2021](https://arxiv.org/pdf/2101.10511) | 주석·다중참조·평가·일관성 관련 본문 | [검토](../../papers/gebd_annotation_uncertainty/review.md) |
| [Zheng 외, EfficientGEBD, ACM MM2024](https://arxiv.org/html/2407.12622v1) | 학습·구조·평가 본문,공식 README | [검토](../../papers/efficient_gebd_compressed/review.md) |
| [Zhang 외, LCVSL, IJCV2024](https://arxiv.org/abs/2309.15431) | 초록·공식 README; PDF 추가 본문 추출 실패 | [검토](../../papers/efficient_gebd_compressed/review.md) |
| [Hwang 외, DiffGEBD, ICCV2025](https://arxiv.org/html/2508.12084v1) | 방법·평가 본문,공식 README | [검토](../../papers/gebd_diffusion_2025/review.md) |
| [Otani 외, Rethinking the Evaluation of Video Summaries, CVPR2019](https://openaccess.thecvf.com/content_CVPR_2019/html/Otani_Rethinking_the_Evaluation_of_Video_Summaries_CVPR_2019_paper.html) | 초록·공식 게재 페이지; PDF 추가 본문 추출 실패 | [검토](../../papers/rethinking_video_summary_evaluation/review.md) |
| [Tang 외, AKS, CVPR2025](https://openaccess.thecvf.com/content/CVPR2025/html/Tang_Adaptive_Keyframe_Sampling_for_Long_Video_Understanding_CVPR_2025_paper.html) | 초록·공식 구현의 특징 추출과 평가 절차 | S2 상세 검토는 다른 담당자의 Task97 참조 |
| [Lin 외, TSM, ICCV2019](https://openaccess.thecvf.com/content_ICCV_2019/html/Lin_TSM_Temporal_Shift_Module_for_Efficient_Video_Understanding_ICCV_2019_paper.html) | 초록·본문의 데이터 이동 비용 설명 | 보조 후보,미재현 |
| [NVIDIA PyNvVideoCodec](https://docs.nvidia.com/video-technologies/pynvvideocodec/pynvc-api-reference/decoder.html) | Simple/ThreadedDecoder 공식 API와 [성능 조건](https://docs.nvidia.com/video-technologies/pynvvideocodec/pynvc-api-prog-guide/application-note.html) | 노트북 적용·호환성·성능 미측정 |
| [Jung 외, Online GEBD, ICCV2025](https://openaccess.thecvf.com/content/ICCV2025/html/Jung_Online_Generic_Event_Boundary_Detection_ICCV_2025_paper.html) | 초록의 온라인·미래프레임 제약 | 후보 확인만,본문 방법 검토·재현 아님 |

별도 외부 요약 블로그를 기술 근거로 사용하지 않았다. 공개 코드 경로만으로 실행 재현을 주장하지 않으며, 원문의 GPU FPS·데이터셋 F1을 우리의 서비스 속도·A로 옮기지 않는다.
