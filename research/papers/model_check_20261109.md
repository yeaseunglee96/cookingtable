# 최신 모델 점검표 (2026-11-09)

**결론:** 지금 쓰는 API 모델은 모두 해당 등급의 최신판입니다. 열린 가중치 판독 모델 중 Qwen3.5-2B의 더 새 2B 크기는 공식 페이지에서 찾지 못했습니다. 가장 큰 변화는 **Claude Haiku 5.5**입니다. Sonnet 5.5의 20분의 1 가격이어서, 앱 판독을 2B로 호스팅할 이유가 크게 줄 수 있습니다. 모델 변경은 사용자 결정이며 아래는 후보 제안입니다.

공식 페이지는 2026-11-09에 읽었습니다. 제조사 수치와 우리 실측을 표에서 나눠 적었습니다.

## 지금 쓰는 모델의 최신 여부

| 지금 쓰는 모델 | 더 새 버전 | 공개 | 가중치·라이선스 | vLLM | 가격(100만 토큰당) | 우리 입력(사진 8~120장) |
|---|---|---|---|---|---|---|
| Qwen3.5-2B (판독) | 2B 크기는 없음. 같은 세대에 0.8B·4B·9B·27B | 2026-02 | 공개, Apache 2.0 | 지원, LoRA 지원 | 자체 호스팅 | 사진 수 제한은 카드에 없음. 우리는 8장 창으로 운영 |
| Qwen3.5-27B (판독 비교) | Qwen3.6-27B(2026-04), Qwen3.8-27B(2026-08) | 카드의 인용 정보 | 공개, Apache 2.0 | 3.6은 vLLM 제작 레시피 있음. 3.8은 카드가 레시피를 연결. 지원 모델 표에는 3.6·3.8 이름이 없음 | 자체 호스팅 | 제한 없음으로 표시. 27B는 서빙 비용이 큼 |
| Claude Sonnet 5.5 (앱 판독·요리 판별·묶기) | 없음. 최신 Sonnet | 2026-09-28(2차 출처) | 비공개 | 해당 없음 | 입력 $2, 출력 $10, 캐시 읽기 $0.10 | 요청당 600장, 20장 초과 시 긴 변 3,000px 이하 |
| GPT-6 Luna (`gpt-6-luna`, 교사·경계 판독) | 없음. 상위에 GPT-6.1 Sol·Terra | 2026-09(2차 출처) | 비공개 | 해당 없음 | 입력 $0.10, 캐시 $0.01, 출력 $0.50 | 사진 입력 지원. 장수 제한은 페이지에 없음. 120장은 우리가 이미 운영 중 |
| gemini-3.8-flash (벤치마크) | 없음. 최신 Flash | 2026-09-02 | 비공개 | 해당 없음 | 입력 $0.75, 출력 $3.75. **2027-01-01부터 $1.50·$7.50** | 이번에 확인하지 않음 |
| EmbeddingGemma 2 (영상 특징) | 없음 | 페이지에 없음(2차 출처 10월 6일) | 공개, Apache 2.0 | 이번에 확인하지 않음 | 자체 호스팅 | 사진·영상 포함 768차원 |
| CLIP ViT-B/16 (영상 특징) | 2021년 모델 | 2021-01 | 공개. 카드에 라이선스 표시 없음 | 해당 없음 | 자체 호스팅 | 장면별 처리 |

- vLLM 최신 안정판은 0.33.0으로, 우리가 D26에서 쓴 버전입니다.
- Qwen4는 학습 중이라는 2차 보도만 있고, 공식 가중치를 찾지 못했습니다. Qwen3.8-Flash-Next는 180B로 소형이 아닙니다.
- gemini-3.8-flash의 가격 인상은 2027년 벤치마크 예산에 반영해야 합니다.

## 새 후보

| 후보 | 제조사 수치 | 우리 실측과 비교한 판단 |
|---|---|---|
| **Claude Haiku 5.5** | 입력 $0.10, 출력 $0.50(프롬프트 10만 토큰 이하). 10만 토큰 초과는 5배. 사진 입력 지원 | D19의 판독 토큰(영상당 입력 11,874, 출력 2,583)을 그대로 쓰면 **영상당 약 $0.0025**입니다(계산값). Sonnet의 약 $0.0495보다 20배 쌉니다. RTX PRO 4500 상시 서버의 손익분기는 시간당 약 15편에서 약 **290편**으로 올라갑니다. 품질은 미측정입니다 |
| Gemma 4 E2B·E4B | Apache 2.0. E2B 2.3B·E4B 4.5B 유효 파라미터, 시각 인코더 150M. MMMU Pro 44.2·52.6. 영상 벤치마크 없음. vLLM 지원, LoRA 지원 | Qwen3.5-2B의 같은 지표가 카드에 없어 비교할 수 없습니다. 영상은 1초 1장 기준 최대 60초로 카드에 적혀 있어 8장 창은 맞지만 120장 입력은 맞지 않을 수 있습니다 |
| Qwen3.8-27B | Apache 2.0. VideoMME 값은 3.6-27B에서만 확인(87.7, 자막 포함) | 우리 기록에서 27B는 EK100 경계에서 S1보다 이득이 없었습니다. 새 세대가 대상 이름을 개선하는지는 근거가 없습니다 |
| Perception Encoder B/16, SigLIP 2 | Apache 2.0. PE core B/16 Kinetics-400 65.6, 저장소 주장은 SigLIP 2·InternVideo2보다 우세 | 경계 점수와의 관계는 미측정입니다. Task 504 결과를 먼저 봅니다 |

## 속도 개선 후보 (제조사 문서, 우리 미측정)

- **서버 시작 시간:** Qwen3.6-27B의 vLLM 레시피는 `--load-format fastsafetensors`와 `--skip-mm-profiling`을 씁니다. 우리 D26의 서버 시작 331초·185초를 줄일 수 있는지 볼 만합니다.
- **처리량:** `--async-scheduling`, `--enable-chunked-prefill`, `VLLM_USE_RUST_FRONTEND=1`이 카드별 레시피에 있습니다. 동시 수요가 16을 넘기 전에는 결정을 바꾸지 않습니다.
- **인코더 분리:** vLLM 블로그는 다중 이미지 요청에서 지연 개선을 보고합니다. 효과가 시작되는 지점은 제3자 글의 동시 약 64뿐이라 확인이 더 필요합니다.
- **LoRA 병합:** 어댑터를 가중치에 합치면 요청별 LoRA 처리 비용이 없어질 수 있습니다. 공식 수치는 찾지 못했습니다.

## 출처

- [Qwen3.5 컬렉션](https://huggingface.co/collections/Qwen/qwen35), [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B), [Qwen3.6-27B](https://huggingface.co/Qwen/Qwen3.6-27B), [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B), [vLLM 레시피](https://recipes.vllm.ai/Qwen/Qwen3.6-27B)
- [vLLM 지원 모델](https://docs.vllm.ai/en/latest/models/supported_models/), [vLLM 릴리스](https://github.com/vllm-project/vllm/releases), [vLLM 인코더 분리](https://vllm.ai/blog/vllm-epd)
- [Claude 모델](https://platform.claude.com/docs/en/about-claude/models/overview), [Claude 가격](https://platform.claude.com/docs/en/about-claude/pricing), [Claude 사진 입력](https://platform.claude.com/docs/en/build-with-claude/vision)
- [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [GPT-6.1 Terra](https://developers.openai.com/api/docs/models/gpt-6.1-terra), [GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol)
- [Gemini 변경 기록](https://aistudio.google.com/docs/changelog), [Gemini 가격](https://aistudio.google.com/docs/pricing), [EmbeddingGemma 2](https://ai.google.dev/gemma/docs/embeddinggemma)
- [Gemma 4 E2B](https://huggingface.co/google/gemma-4-E2B-it), [Gemma 4 E4B](https://huggingface.co/google/gemma-4-E4B-it), [Gemma 4 기술 보고서](https://arxiv.org/abs/2607.02770)
- [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224), [Perception Encoder](https://github.com/facebookresearch/perception_models), [CLIP](https://huggingface.co/openai/clip-vit-base-patch16)
