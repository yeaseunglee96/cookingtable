# LFS 저장공간 지도

현재 저장소의 실제 Git LFS 목록으로 폴더별 용량 지도, 큰 파일 목록, 로컬 캐시, 에셋 내부 구성과 배포 준비 화면을 생성합니다. 정적 보고서 생성·제공은 Python 표준 라이브러리와 Git LFS만 사용합니다. 선택적인 호스트 변경 감시에는 watchdog을 사용합니다. 외부 CDN·API·모델 호출은 없습니다.

## 실행

저장소 루트에서:

```powershell
python tools/storage_audit/scan.py
```

생성된 `tools/storage_audit/output/index.html`을 더블클릭합니다. 서버 없이도 폴더 탐색·종류별 보기·검색·페이지 이동·검토 계획 내보내기가 됩니다. `스캔 파일 열기`로 다른 PC가 생성한 `data.json`도 볼 수 있습니다.

브라우저 미리보기가 필요하면:

```powershell
python tools/storage_audit/serve.py
```

`http://127.0.0.1:8765`에서 엽니다. 서버는 생성된 보고서의 정해진 5개 자산과 루트 페이지, 변경 여부를 알리는 `/api/status`만 제공합니다. 저장소 루트나 `.env`, 감시 로그·PID 파일은 제공하지 않습니다. `Ctrl+C`로 종료합니다.

## 삭제·복원 후 전체 재스캔 없이 갱신

이미 보고서가 있으면 초기 `scan.py` 실행은 생략합니다. Windows에서 감시 환경을 한 번 준비합니다.

```powershell
python -m venv tools/storage_audit/.venv
& ./tools/storage_audit/.venv/Scripts/python.exe -m pip install -r tools/storage_audit/requirements.txt
& ./tools/storage_audit/watch.ps1
```

`watch.ps1`은 감시 프로세스를 숨겨진 창으로 실행합니다. 같은 보고서에 중복 감시를 시작하지 않습니다. 중지는 `& ./tools/storage_audit/watch.ps1 -Stop`입니다. PC를 재부팅했으면 이 스크립트로 감시를 다시 시작합니다. OS 시작 프로그램이나 작업 스케줄러에는 등록하지 않습니다.

다른 OS나 전경 실행은:

```sh
python -m venv tools/storage_audit/.venv
tools/storage_audit/.venv/bin/python -m pip install -r tools/storage_audit/requirements.txt
tools/storage_audit/.venv/bin/python tools/storage_audit/watch.py
```

감시기는 기존 `data.json`을 유지하며 OS 파일 변경 알림을 받습니다. **파일 삭제·복원·이름 변경 때는 해당 경로와 관련된 LFS 캐시 객체만 다시 확인**합니다. 폴더 삭제·이동은 기존 메모리 목록에서 그 아래의 경로만 확인하며 디렉터리 전체를 다시 걷지 않습니다. 통계는 이미 가진 목록으로 다시 합산합니다. 매번 Git 전체 이력이나 모든 미디어를 읽거나 해시를 재계산하지 않습니다.

감시 시작 시에는 중단 중 변경을 반영하기 위해 현재 index와 기존 경로의 메타데이터, LFS 캐시를 한 번 대조합니다. Git index가 바뀐 경우에만 현재 LFS 목록을 갱신하며 `--all` 전체 이력 스캔은 실행하지 않습니다. Git refs 변경 이후의 전체 이력 수치는 이전 전체 스캔 시점의 값으로 표시합니다. 과거 이력 통계 자체를 새로 계산할 때만 명시적으로 `scan.py`를 다시 실행합니다.

Docker 또는 `serve.py`로 연 화면은 약 3초마다 작은 상태 응답만 확인하고, 보고서 버전이 바뀔 때만 새 데이터를 받습니다. 폴더 위치·검색·필터·선택 계획을 유지합니다. **변경 반영 ↻** 버튼도 전체 스캔을 실행하지 않고 최신 보고서만 받습니다. 가져온 다른 PC의 JSON 스냅샷은 자동으로 덮어쓰지 않으며, 버튼을 누르면 서버 보고서로 돌아갑니다. `file://`로 더블클릭한 보고서는 정적 보기이므로 자동 갱신이 필요하면 Docker/로컬 HTTP 주소를 사용하세요.

기본 지도는 **이 PC 실제 파일** 기준입니다. 삭제한 파일은 지도 면적과 작업 파일 용량에서 빠집니다. Git에 추적된 상태라면 목록에는 `파일 없음`과 로컬 `0 B`로 남고, Git의 LFS 참조 용량과 객체 캐시는 그대로일 수 있습니다. **Git의 LFS 참조**로 면적 기준을 바꾸어 비교할 수 있습니다. `git rm` 등으로 index에서 제거하면 추적 목록도 갱신됩니다. 감시기는 파일을 삭제하거나 Git 작업을 대신 실행하지 않습니다.

상단 **변경 감지 중** 표시와 heartbeat로 감시 동작 여부를 알립니다. 프로세스가 꺼지거나 갱신이 실패하면 마지막 정상 보고서는 유지하고 감시 중지·오류를 표시합니다. 네트워크 파일시스템처럼 네이티브 알림이 보장되지 않는 저장소에는 이 실시간 모드를 가정하지 마세요.

## 에셋 내부 구성

`에셋 내부` 탭은 `research/asset_index.json`과 ZIP의 중앙 디렉터리 목록을 대조합니다. SHA256로 저장된 객체를 원래 실험 경로와 파일 종류로 분류하며, 여러 경로가 참조하는 객체는 첫 원래 경로에 한 번만 배정합니다. ZIP 내용을 추출하거나 미디어 본문을 읽지 않습니다. 변경되지 않은 ZIP별 분석 결과는 메타데이터 지문으로 재사용합니다.

2026-10-19 확인한 자료는 ZIP 28개, 14.38GB입니다. 29,782개 고유 객체가 33,965개 원래 경로에서 참조됩니다. 전환 구간 실험 `lfs_transition_windows_20261012`가 13.01GB, 조리 구간 실험 `lfs_cooking_only_20261012`가 0.90GB이며, PNG가 14.13GB로 대부분입니다. 생성 코드 `tools/handoff/prepare_git_handoff.py`는 SHA256로 중복을 제거하고 약 512MiB씩 `ZIP_STORED`로 묶습니다. 따라서 일반 압축처럼 크기가 줄어드는 형식이 아닙니다. 실제 복원은 `tools/handoff/handoff.py`가 이 인덱스와 ZIP을 사용합니다. 원본 영상과 별도인 과거 실험의 이미지·입력 묶음·보고서 자산 보관본입니다.

```powershell
python tools/storage_audit/scan.py --repo C:/path/to/repo --output C:/reports/storage-map
python tools/storage_audit/scan.py --skip-history
python -m unittest discover -s tests -p test_storage_audit.py
```

출력 디렉터리는 보고서 전용으로 지정하세요. 생성기는 그 안의 `index.html`, `style.css`, `app.js`, `data.js`, `data.json`만 갱신합니다. 출력은 로컬 Git 제외 대상입니다. 보고서에는 저장소 상대 경로와 OID가 있으므로 내부 자료로 취급합니다. 절대 원본 경로·환경변수·키·원격 인증 URL·파일 내용은 수집하지 않습니다.

## 수치의 의미

| 표시 | 집계 방법 |
|---|---|
| 현재 경로의 LFS 용량 | `git ls-files --stage -z`와 `git cat-file`로 stage-0 index의 LFS 포인터만 배치 조회. staged 추가·삭제도 반영. 같은 OID의 여러 경로도 각각 합산 |
| 중복을 제외한 LFS 객체 | 위 목록을 SHA256 OID로 중복 제거한 합계 |
| 작업 파일 | 경로별 실제 파일 길이. LFS 포인터·누락·크기 불일치는 다운로드 완료와 별도 표시 |
| 로컬 객체 캐시 | `git lfs env`의 LocalMediaDir을 순회. 64자리 객체 파일만 합산하며 미완료 임시파일은 제외 |
| 현재 체크아웃 밖의 캐시 | 캐시에 있지만 현재 index의 OID에 없는 객체. 삭제 가능량을 의미하지 않음 |
| 전체 refs | `git lfs ls-files --all --json`으로 로컬에 알려진 refs의 OID를 중복 제거. fetch하지 않으며 reflog만의 객체나 서버 전용 객체는 포괄하지 않음 |
| 드라이브 여유 공간 | 저장소가 위치한 파일시스템 전체의 여유 용량 |

단위는 1GB = 10⁹바이트입니다. 논리 파일 길이를 재므로 NTFS 압축·중복 제거·하드링크의 실제 디스크 할당량과 다를 수 있습니다. LFS 원격 과금 용량, 다른 PC, Docker/PostgreSQL 볼륨과 미추적 파일은 포함하지 않습니다. 큰 파일 전체를 읽거나 전체 해시를 다시 계산하지 않습니다. 스캔은 시점별 스냅샷이므로 동시에 다른 프로세스가 파일을 바꾸면 다시 생성해야 합니다.

검토 항목은 겹칠 수 있습니다. 예를 들어 TRASH 안의 분석 프레임은 두 항목에 모두 들어갑니다. 계획 선택 합계는 **경로 기준으로 중복을 제거**하고 내보낸 계획에는 경로 합계와 OID 고유 합계를 모두 기록합니다. 계획은 작업을 실행하는 스크립트가 아닙니다.

원본·라벨·AI 초안·사람 검수 상태·모델 설정은 변경하지 않습니다. `TRASH`라는 이름이나 프레임이라는 종류만으로 삭제 가능하다고 판정하지 않습니다. 원본·추출 설정·요청/응답·실험 참조·담당자·백업을 확인한 뒤 별도 정리 작업에서 결정합니다. 추적 경로를 삭제해도 과거 커밋의 LFS 객체나 원격 저장 공간이 즉시 사라지는 것은 아닙니다.

## 서버 배포 준비

지금은 로컬 보고서입니다. 서버가 생기면 **대시보드 배포**와 **본 서비스의 데이터 배치**를 나눠 진행합니다.

대시보드는 생성된 정적 보고서만 포함해 아래처럼 배포할 수 있습니다. build context를 이 디렉터리로 한정하고 `.dockerignore`도 허용 목록으로 구성했습니다. 영상, `.git`, DB, 비공개 키는 이미지에 들어가지 않습니다. 컨테이너는 저장소를 마운트하거나 스캔하지 않습니다.

```powershell
python tools/storage_audit/scan.py
docker compose -f tools/storage_audit/compose.yaml config
docker compose -f tools/storage_audit/compose.yaml up --build -d
```

기본 포트는 호스트의 `127.0.0.1:8765`입니다. 다른 포트가 필요하면 `STORAGE_MAP_PORT`를 지정합니다. 컨테이너는 읽기 전용 파일시스템·비루트 사용자로 실행합니다. `output` 보고서 디렉터리만 읽기 전용으로 연결하므로 호스트 감시기가 갱신한 보고서를 이미지 재빌드 없이 제공합니다. 감시 로그·잠금 파일은 이미지 빌드와 HTTP 제공 대상에서 제외됩니다. 서비스 코드 자체를 바꿨을 때만 이미지를 다시 빌드합니다. 서버 환경에서는 인증과 TLS를 갖춘 리버스 프록시 뒤에서 제공하고, 인증 없이 외부에 열지 않습니다. 이미지 베이스 태그는 서버 인수 시 승인된 다이제스트로 고정하세요. 감시기는 저장소를 가진 서버 호스트에서 별도로 실행합니다. 이 도구는 원격 배포나 자료 업로드를 수행하지 않습니다.

본 서비스의 권장 저장 계층:

| 자료 | 배치 | 연결·보존 기준 |
|---|---|---|
| 서비스 코드·스키마·설정 템플릿 | 서비스 이미지 / 일반 Git | 저장소 전체 `COPY . .` 대신 명시적 복사와 작은 build context 사용 |
| 원본·파생 영상 | 비공개 미디어 저장소 또는 영구 데이터 볼륨 | 원본 SHA256/OID, 파생 관계, 출처, 권한 유지. 필요한 원본만 선택 다운로드 |
| 라벨·프로젝트·관측·처리 영수증 | 일반 Git 보존 + 서비스 DB | 원본 OID와 연결하고 검수·합의·AI 초안을 구분. 이력 덮어쓰기 금지 |
| 연구 압축자료·실험 특징 | 별도 연구 보관소 | 체크섬, 재현 실행, 원본 참조와 소유자 유지 |
| 프레임 | 작업별 캐시 | 재생성 조건·요청/응답 연결 검증 후 보존 주기. Git ignore 추가만으로 이미 추적된 객체는 제거되지 않음 |
| PostgreSQL | 영구 볼륨 | 기존 `db/compose.yaml`의 DB는 개발용. 서버 비밀값 주입, 네트워크, 마이그레이션·복원 계획을 별도 확정 |
| DB 백업 | 별도 백업 저장소 | 암호화·복원 검증·보존 기간·담당자. Git 백업 파일 크기와 운영 DB 용량은 구분 |
| LabelingStudio.exe | Windows 릴리스 저장소 | 서버 컨테이너와 별도 배포 |

서버 clone/CI에서 전체 미디어를 자동 다운로드하지 않도록 최초 checkout 전에 `GIT_LFS_SKIP_SMUDGE=1`을 적용하고, 필요한 파일만 `git lfs pull --include="<정확한 경로>" --exclude=""`로 받습니다. POSIX 셸 예: `GIT_LFS_SKIP_SMUDGE=1 git clone <repo-url>`. PowerShell에서는 `$env:GIT_LFS_SKIP_SMUDGE='1'` 설정 후 clone하며, 해당 세션의 환경변수 범위를 관리하세요. 기존 저장소 설정은 이 도구가 변경하지 않습니다.

서버 스펙·미디어 저장 방식·배포할 서비스·인증 방식은 아직 미정이므로 인프라를 만들거나 실제 데이터를 옮기지는 않았습니다. 서버 결정 후 역할별 용량, 동시 처리량, 전송량과 백업 복구 시간을 기준으로 구체화합니다.

근거: [Git LFS 동작](https://git-lfs.com/), [ls-files 집계 범위](https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-ls-files.adoc), [prune 보존 규칙과 dry-run](https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-prune.adoc), [LFS 설정](https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-config.adoc), [Docker build context와 ignore](https://docs.docker.com/build/concepts/context/).
