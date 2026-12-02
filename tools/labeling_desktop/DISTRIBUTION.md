# Windows 앱 배포

Windows x64용입니다. 저장소 루트의 `LabelingStudio.exe`는 Git LFS에 게시되어 있습니다.
팀원은 최신 master의 실제 실행 파일을 받아 더블클릭하면 됩니다.
Python, Node, 명령 프롬프트, 로컬 웹 서버, Docker 설치는 필요 없습니다.

관리자가 전달하는 `Robotable-LabelingStudio-Windows-x64.zip`을 받은 경우에는
먼저 압축을 풀고 `LabelingStudio.exe`를 실행합니다. ZIP 내부에서 직접 실행하지 마세요.
ZIP은 실행 파일, 사용 안내, 팀 전달 문구 및 제3자 라이선스를 포함하며 API 키와 영상은 포함하지 않습니다.
소스와 재빌드 방법은 이 저장소의 `tools/labeling_desktop/`에서 제공합니다.
팀원은 자신의 API 키를 앱 설정에 입력하거나 자신의 비공개 `.env` 파일을 지정합니다.

관리자용 Git 수신 명령:

```sh
git pull --ff-only origin master
git lfs pull --include=LabelingStudio.exe --exclude=
```

Git LFS 없이 텍스트 포인터만 받은 파일은 실행 파일이 아닙니다.
앱의 실제 크기는 약 111 MB입니다. 배포 ZIP은 로컬 배포 폴더에서 별도로 전달합니다.

## 작업 제외 영상

- `볶음밥_1280p_53m33s_8625f744d441`: 담당자가 분할 완료를 알림. 중복 AI 분석·라벨링에서 제외.
- 원본 경로: `video/볶음밥_1280p_53m33s_8625f744d441/볶음밥_1280p_53m33s_8625f744d441.mp4`
- LFS SHA256: `8625f744d441929dbfc26e4deb148dec6ac1008b53fca76f5d45f7dd1ad3fd94`
- 2026-10-14 원격 확인 시 원본만 존재하고 해당 폴더의 라벨 CSV/JSON은 없음. 완료 결과는 별도 전달받아 확인할 것.

복사해서 보낼 안내는 `TEAM_MESSAGE.txt`를 사용합니다.
