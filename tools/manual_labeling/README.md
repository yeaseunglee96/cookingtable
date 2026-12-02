# 1080p 요리 영상 수동 라벨링

다른 PC에서도 이 저장소를 연 뒤 **"라벨링부터 할게"**라고 요청하면 `AGENTS.md`의 절차로 실행할 수 있습니다.

## 처음 실행

필요 도구: **Git + Git LFS, Python 3.12 이상, Node.js 20 이상, Docker Desktop**.
Docker Desktop을 Linux 컨테이너 모드로 켭니다. 수동 라벨링에는 API 키, 유료 모델 호출, pip 설치, ffmpeg, GPU가 필요하지 않습니다.

이미 저장소가 있다면 저장소 루트에서:

```powershell
git pull --ff-only
python tools/manual_labeling/bootstrap.py
```

Windows에서는 저장소 루트의 **`start-labeling.cmd`를 더블클릭**해도 됩니다.

처음 복제할 때는 전체 연구 자산 대신 현재 영상만 받을 수 있습니다:

```powershell
$env:GIT_LFS_SKIP_SMUDGE = '1'
git clone https://lab.ssafy.com/s15-final/S15P31E109.git
Remove-Item Env:GIT_LFS_SKIP_SMUDGE
cd S15P31E109
python tools/manual_labeling/bootstrap.py
```

실행기는 영상 5개만 LFS에서 다운로드하고 SHA256을 검사합니다. 기존 팀 `db/compose.yaml`로 DB를 시작하며, 로컬 비밀번호는 `db/.env`에 새로 생성되고 공유하지 않습니다. DB가 없으면 생성하고 수동 라벨링 스키마와 체크포인트를 복원합니다. 기존 DB와 라벨은 삭제하지 않습니다. 연구 DB 전체 스냅샷의 복원은 수동 라벨링 시작에 필요하지 않습니다.

라벨링 화면: <http://127.0.0.1:18766/>.
다른 서비스가 포트를 쓰면 `python tools/manual_labeling/bootstrap.py --port 18767`로 실행합니다.
준비만 확인하려면 `--prepare-only`, 브라우저 없이 서버만 시작하려면 `--no-open`을 사용합니다.
이미 영상을 받았고 오프라인이라면 `--skip-fetch`를 사용합니다. 파일 해시 검사는 생략하지 않습니다.

## 구간 입력

- 동작이 바뀌는 지점에서 **B**: 앞 구간 저장 후 다음 구간 시작.
- **S / E**: 현재 재생 시각을 시작 / 끝으로 입력. **Enter**: 구간 저장.
- 행을 클릭하면 경계·라벨·메모를 수정할 수 있습니다. 동작 라벨은 선택 사항입니다.
- 1프레임·1초·5초 이동과 배속 재생을 지원합니다. 한 프레임 이동은 명목 fps 기준입니다.
- 브라우저에 즉시 보관하고 PostgreSQL에 자동 저장합니다. **DB 저장됨** 표시를 확인합니다.
- 현재 영상 CSV 내보내기는 현재 라벨의 파일 백업입니다. DB 체크포인트는 전체 수정 이력을 보존합니다.

## 영상 5개

| 영상 | 길이 | 원본 제작자 |
|---|---:|---|
| 청경채 볶음 | 3:16 | Takeout Made Easy |
| 계란·채소·치즈 볶음 | 1:47 | Wok with Tak |
| 닭고기 굽기 | 3:14 | Wok with Tak |
| 닭고기·채소 볶음 | 8:07 | 1empyre |
| 전분 입힌 닭고기 볶음 | 2:00 | Wok with Tak |

모두 **1920×1080 H.264**이며 저해상도 자료를 확대하지 않았습니다. 설명·자막·삽입 그래픽이 있는 부분을 피해 조리 영역이 크게 보이는 단일 연속 구간을 선택했습니다. 전체 요리 과정이 아닌 중간 단계가 포함됩니다. 시간축 연결이나 배속 변환은 없습니다. 하나의 2224×1080 원본은 좌우를 잘라 사용했습니다.

`manifest.json`에 원본 링크, 원본 시작/끝, crop 좌표, 해시, 프레임률, 시각 점검 기록을 보존합니다. **원본 시각 = 재생 시각 + source_offset_s**입니다. 5초 간격 및 양끝 총 228장을 점검하고 모든 재생 파일을 엄격 디코딩 검사했습니다. 표본 점검이므로 짧은 같은 화각 편집이나 미세한 흔들림을 완전히 배제하지는 않습니다. 수증기와 자연스러운 손 가림은 남아 있습니다.

제작자 3명과 닭고기 요리가 여러 개 포함된 시범 세트입니다. B2C 전체 환경을 대표하는 최종 평가 세트는 아닙니다. 청경채 영상은 이전 개발 실험에 노출되어 `development_exposed=true`입니다. 각 제작자의 원본 이용 조건이 적용되며, 이전 Breakfast 데이터셋의 CC BY 4.0 표시는 적용되지 않습니다.

## 저장 후 다른 PC로 이어가기

각 PC의 Docker DB는 별개입니다. 현재 화면에서 **DB 저장됨**을 확인한 뒤:

```powershell
python tools/manual_labeling/checkpoint.py export
git add tools/manual_labeling/checkpoints/latest.json
git commit -m "Save manual cooking labels"
git push
```

다음 PC에서 `git pull --ff-only` 후 실행하면 체크포인트가 자동 복원됩니다. 현재 체크포인트에는 이전 영상 등록 기록도 보존하지만 라벨링 목록은 새 1080p 영상 5개입니다. 초기 공유 시점에는 사람 구간 라벨이 없습니다.

복원은 기존 수정 이력을 덮어쓰지 않고 빠진 레코드만 추가합니다. 같은 영상·버전에 내용이 다른 이력이 있으면 전체 복원을 취소합니다. 두 PC에서 동시에 같은 영상을 수정하면 충돌이 생길 수 있으므로 PC를 옮길 때 먼저 export/commit/push하세요. 충돌 시 `checkpoint.py export --file local-history.json`으로 별도 백업하고 두 이력을 비교합니다.

DB: `robotable_research.manual_labeling.video` / `annotation_revision`.
이력은 DB에 남으며 서버는 localhost에만 바인딩합니다. 로그와 개인 인증정보는 Git에 포함하지 않습니다.

## 파일

- `bootstrap.py`, `start-labeling.cmd`, `start-labeling.ps1`: 새 PC 준비 및 실행
- `server.py`, `schema.sql`, `index.html`, `app.js`, `style.css`: 로컬 플레이어와 DB 저장 API
- `video/<요리_해상도_길이_OID>/`: Git LFS로 공유하는 실제 재생 영상 5개 (약 1.03GB)
- `checkpoints/latest.json`, `checkpoint.py`: 전체 수동 DB 이력의 내보내기/안전한 복원
- `manifest.json`, `review/*.jpg`, `verification1080.json`: 출처와 영상 품질 검증 기록
- `preview.png`: 라벨링 화면 미리보기

다운로드 후보, 서명된 CDN 메타데이터, 처리 중간 프레임, 저해상도 원본은 현재 배포에 필요하지 않아 포함하지 않습니다. `verification1080.json`은 원래 PC에서의 영상 점검 기록이며, 새 PC 실행 시 파일 해시와 DB 상태를 다시 검사합니다.

## OID 영상 폴더와 CSV 공유

영상 경로는 저장소의 video/manifest.csv 및 도구의 영상 등록 목록으로 연결됩니다. 현재 영상 CSV 버튼은 start_s,end_s,label만 내보냅니다. 다운로드한 파일을 해당 영상 폴더의 labels_작성자.csv로 제출하세요. 메모/불확실/DB 이력은 CSV에 포함되지 않으며 기존 저장소에 남습니다. CSV 불러오기는 현재 선택 영상에 적용하므로 원본 영상을 먼저 선택하세요. 이전 JSON 백업 불러오기는 계속 지원합니다.
