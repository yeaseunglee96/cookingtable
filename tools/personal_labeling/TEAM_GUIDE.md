# 팀원 안내: Windows 앱으로 AI 초안 검수, 원본은 LFS, 라벨은 JSON 제출

아래 내용을 팀원에게 전달하면 됩니다.

> Windows **LabelingStudio.exe**를 사용해 주세요.
>
> 1. 저장소를 최신화하고 루트의 **LabelingStudio.exe**를 더블클릭하세요. CMD, Python 설치, 브라우저 서버, PostgreSQL, Docker는 팀원 PC에 필요 없습니다. 실행 파일이 LFS pointer라면 Git LFS로 실행 파일을 먼저 받으세요.
> 2. 작성자 이름을 입력하고 원본 영상을 앱에 끌어놓으세요. **가능하면 원본 1080p 이상**으로 가져와 주세요. 저해상도를 확대하기보다는 실제 원본 해상도를 권장합니다.
> 3. 설정에서 Gemini API 키 또는 비공개 .env를 지정하고 **AI 1초 단위 분석**을 누릅니다. 영상의 각 1초 프레임을 분석해 구간 초안을 만들며, 중단 후 이어서 분석할 수 있습니다.
> 4. 왼쪽 목록에서 구간을 선택합니다. 아래 타임라인의 경계를 끌거나 오른쪽 **미세 조정**에서 시간·라벨·메모를 수정한 뒤 **검수 완료**를 누르세요. Space는 재생, ←/→는 한 프레임, B는 구간 나누기입니다.
> 5. 모든 구간을 검수한 뒤 **검수 결과 제출**로 관리자에게 **JSON만 제출**하세요. 영상 SHA256, AI 관찰 근거·사용량, 사람 검수 결과가 포함됩니다. CSV도 함께 저장됩니다.
> 6. 원본이 LFS에 아직 없다면 영상 원본도 관리자에게 한 번 전달해 등록을 요청하세요. 이후 같은 영상의 라벨은 JSON만 보내면 됩니다.
>
> 원본 파일은 라벨링 전후에 자르거나 재인코딩하지 마세요. 파일 바이트가 바뀌면 다른 SHA256으로 취급합니다. 프로젝트는 각 PC의 사용자 데이터 폴더에 자동 저장됩니다. 제출 JSON과 원본을 별도로 보관하세요. AI 초안은 사람이 검수하기 전까지 제출할 수 없습니다.

기존 1080p 공유 영상 중 필요한 파일만 받을 때:

```powershell
git lfs pull --include="tools/manual_labeling/videos1080/<영상파일명>.mp4" --exclude=""
```

등록 목록은 `video-registry.json`입니다. LFS는 원본의 보관·공유, SHA256은 동일 파일의 식별을 담당합니다.
Windows 앱이 로컬에서 원본 SHA256을 계산합니다. AI 분석을 시작할 때만 각 초의 JPEG 프레임이 Gemini로 전송됩니다.
기존 브라우저 편집기는 과거 자료 복구용으로만 남겨 둡니다. 기존 CSV/JSON은 앱의 **기존 라벨 불러오기**로 옮길 수 있습니다.

## 관리자: 새 원본 등록

새 영상은 `docs/team_labeling/videos/`에 그대로 복사합니다. 이 디렉터리는 모든 확장자를 LFS로 추적합니다.
해시가 없는 구버전 JSON은 전체 해시를 포함한 새 JSON으로 다시 내보내 달라고 요청하세요.

```powershell
git add docs/team_labeling/videos/<원본파일명>.mp4
python tools/personal_labeling/collect.py register --file docs/team_labeling/videos/<원본파일명>.mp4 --metadata <팀원JSON파일>
```

`--metadata` 대신 관리자 확인 값 `--duration <초> --width 1920 --height 1080 --fps 30`도 사용할 수 있습니다.
등록기는 실제 원본을 해시 계산하고 Git index의 LFS pointer와 대조합니다. 해상도·길이·FPS는 제출 메타데이터 또는 관리자가 확인한 값이므로 신규 영상은 실제 재생 정보도 확인하세요.

원본과 `video-registry.json`을 commit/push하면 팀에 공유됩니다. stage/등록만으로 원격 LFS 업로드가 끝나지는 않습니다.
SHA256이 이미 등록된 원본은 중복 등록하지 않습니다.

## 관리자: JSON을 PostgreSQL에 취합

DB 실행: `node db/scripts/local-db.mjs up`. 기존 `robotable_research`를 사용하며, 없을 때만 새로 생성합니다.
등록된 실제 영상 파일을 LFS에서 받아 두어야 수집기가 다시 해시를 확인할 수 있습니다.

```powershell
# 먼저 전체 입력을 검증합니다. 이 명령은 DB에 쓰지 않습니다.
python tools/personal_labeling/collect.py import <팀원A.json> <팀원B.json> --dry-run

# 모두 검증되면 한 트랜잭션으로 저장합니다.
python tools/personal_labeling/collect.py import <팀원A.json> <팀원B.json>
```

SHA256·LFS 원본·영상 크기/해상도/길이/FPS·작성자·구간 범위/겹침을 검증합니다. Windows 앱의 AI 출처도 보관하며, 미검수 구간은 거부합니다.
입력 중 하나라도 잘못되면 제출 라벨은 저장하지 않습니다. 미작업 영상은 제출에서 제외합니다.
같은 라벨 내용의 재제출은 중복 저장하지 않고, 수정본은 새 이력으로 추가합니다.
영상 하나에 여러 작성자가 제출해도 서로 덮어쓰지 않습니다.

테이블: `robotable_research.team_labeling.video`, `team_labeling.submission`.
최신 제출 조회: `SELECT * FROM team_labeling.latest_submission;`.
기존 `manual_labeling`의 사용자 영상·라벨 이력은 변경하지 않습니다.

수신자를 비워둔 axmap 쪽지 초안은 `completion-message.json`입니다. 수신자 지정 전에는 전송하지 않습니다.
