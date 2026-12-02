# 쿠킹테이블 (Cooking Table)

> 요리하면서 찍으면 레시피 카드가 완성되는 앱

조리 영상을 올리면 AI가 영상을 단계별로 나누어 레시피 카드를 만들고, 그 결과를 블로그 글과 숏폼 영상으로 만들어 자동 게시합니다.

SSAFY 15기 자율 프로젝트(팀 E109, 2026.10~11)의 결과물입니다. 기업 연계 과제인 "조리 영상의 단계 경계 찾기" 연구와, 그 연구를 실제로 쓰는 앱을 함께 만들었습니다.

| 앱 홈 | 레시피 카드 | 숏폼 스타일 고르기 |
|---|---|---|
| <img src="docs/images/home.png" width="220"> | <img src="docs/images/recipe_card.png" width="220"> | <img src="docs/images/shortform_style.png" width="220"> |

| 자동 게시된 블로그 글 | 자동 게시된 YouTube Shorts |
|---|---|
| <img src="docs/images/blog_post.png" width="400"> | <img src="docs/images/youtube_shorts.png" width="400"> |

- 블로그: https://robotable-cookingtable.blogspot.com/
- YouTube: https://www.youtube.com/@cookingtablekr

## 전체 구조

```mermaid
flowchart LR
  subgraph Phone["앱 (Expo · React Native)"]
    CAP["촬영·영상 선택"] --> UP["16MB 조각 이어 올리기<br/>sha256 확인"]
    RES["레시피 카드·단계 확인"]
    SHARE["블로그·숏폼 만들기"]
  end
  subgraph Server["서버 (Spring Boot · PostgreSQL)"]
    AUTH["auth-service<br/>소셜 로그인·JWT"]
    REQ["request-service<br/>업로드·분석 요청"]
    APP["app-service<br/>영상 분석·기록·게시"]
  end
  VLM["VLM 판독<br/>(S1~S4 연구 결과 적용)"]
  SNS["Blogger · YouTube<br/>Instagram · 네이버 카페"]

  UP --> REQ --> APP --> VLM
  APP --> RES
  SHARE --> APP --> SNS
  Phone --> AUTH
```

영상 분석은 연구에서 정한 4단계로 나뉩니다.

| 단계 | 하는 일 |
|---|---|
| S1 전이 후보 검출 | 화면이 크게 바뀌는 지점을 싸게 찾아 단계 경계 후보를 만든다 |
| S2 프레임 선별 | 후보 주변에서 모델에 보낼 프레임만 골라 비용을 줄인다 |
| S3 VLM 판독 | 고른 프레임을 시각 언어 모델이 보고 지금 무슨 조리 단계인지 읽는다 |
| S4 구간·경계 산출 | 판독 결과를 이어 붙여 최종 단계 구간과 경계 시각을 만든다 |

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 앱 | Expo SDK 58, React Native 0.88, React 19, TypeScript, Expo Router |
| 서버 | Java 17, Spring Boot 4.1, PostgreSQL, Flyway |
| 영상·음성 | ffmpeg, Google Cloud TTS |
| AI | Gemini, Claude, Qwen 계열 VLM, Gemma 임베딩 |
| 게시 | Blogger·YouTube Data API, Instagram Graph API, 네이버 카페 API (OAuth) |
| 연구 | Python, 영상 단위 짝 부트스트랩 등 통계 검증 |

## 폴더 구성

| 폴더 | 내용 |
|---|---|
| `apps/cooking_app` | 모바일·웹 앱 |
| `services/app-service` | 앱 서버: 기록, 영상 분석, 숏폼 렌더링, SNS 게시 |
| `services/auth-service` | 로그인 서버: 카카오·네이버·구글·이메일 로그인, 토큰 발급 |
| `services/request-service` | 업로드·분석 요청 서버 |
| `experiments` | 연구 실험 코드와 보고서 ([핵심 실험 요약](experiments/README.md)) |
| `research` | 논문 검토, 방법론 결정 문서 |
| `tools` | 라벨링 도구, 관리자 대시보드, 보고서 변환기 등 |
| `docs`, `presentations` | 설계·인수 문서, 발표 원고 |
| `db`, `infra`, `tests` | DB 스키마, 서버 설정, 공용 테스트 |

## 실행 방법

비밀값은 저장소에 없습니다. 각 서비스의 `deploy/*.env.example`을 참고해 환경 변수를 넣어야 합니다.

```sh
# 앱
cd apps/cooking_app
npm install
npm run web        # 브라우저
npm run android    # Android 기기·에뮬레이터
npm test           # 단위 시험

# 앱 서버 (PostgreSQL 필요)
cd services/app-service
./mvnw test
./mvnw spring-boot:run   # APP_DB_URL, APP_DB_USER, APP_DB_PASSWORD 필요
```

숏폼 카드의 제목 글꼴(리틱체)은 재배포가 금지되어 저장소에서 뺐습니다. 서버에서 숏폼을 만들려면 [글꼴 안내](services/app-service/src/main/resources/fonts/README.txt)를 따라 직접 받아 넣어야 합니다.

## 이 저장소에 없는 것

- **커밋 기록:** 원본은 SSAFY GitLab에 있습니다. 팀원 이메일 보호를 위해 현재 파일만 옮겼습니다.
- **데이터와 결과 원본:** 조리 영상, 추출 프레임, 임베딩, 실행 결과 원본(`runs/`, `.jsonl`, 큰 JSON/CSV), 데이터 폴더(`data/`, `video/`, `Dataset/`)는 용량과 저작권 때문에 제외했습니다. 그래서 일부 실험 README가 가리키는 파일은 이 저장소에 없습니다.
- **운영 서버:** 프로젝트 기간이 끝나 서버가 내려갔습니다. 블로그·YouTube에 게시된 결과물은 남아 있습니다.

## 만든 사람

팀 E109가 함께 만들었습니다: 이예승, 장효준, 진미리, 모진성, 박재현, 고지혁

### 이예승이 맡은 부분

개발은 Claude Code 에이전트와 협업했습니다. 이예승은 요구사항 정의, 설계 판단, 시험·실기기 QA, 병합과 운영을 맡았습니다.

- **S2 프레임 선별 연구:** 오라클 시뮬레이션으로 프레임 절감 규칙을 제안했습니다. 이후 실제 Gemini 판독(310회, 617회)과 영상 단위 짝 부트스트랩으로 검증해, 시뮬레이션보다 손실이 크다는 것을 확인하고 기각을 제안했습니다.
- **앱:** 기획서 작성, PWA에서 Expo로 전환, 조각 업로드 클라이언트, 기록 동기화 큐, 결과·공유 화면
- **숏폼:** ffmpeg 렌더러, 스타일 8종, TTS와 내 목소리 기능
- **SNS 자동 게시:** Blogger·YouTube Shorts·Instagram·네이버 카페 연동
- **app-service:** 기록 API와 초기 DB 스키마
- **QA와 출시:** 출시 전 QA 결함 수정, 실기기 QA 목록 작성, 앱 버전 출시

S1 후보 검출, VLM 서빙과 파인튜닝, 업로드 서버, 로그인 서버, 보상·출금 등은 다른 팀원이 주로 맡았습니다.

## 글꼴 라이선스

- Pretendard: SIL Open Font License (`Pretendard-LICENSE.txt`)
- 리틱체(REATIC): 재배포 금지, 파일 미포함 (`REATIC-LICENSE.txt`)
