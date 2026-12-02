# 팀 라벨링 원본 영상

새 영상은 `videos/`에 원본 파일 그대로 보관합니다. 가능하면 원본 1080p 이상을 사용합니다.
라벨 JSON은 영상 SHA256으로 매칭하므로 라벨링 후 영상을 재인코딩하거나 자르지 않습니다.
기존 1080p 영상 5개는 이미 LFS에 있고 개인판 등록 목록에서도 사용할 수 있습니다.

관리자는 원본을 LFS로 stage한 뒤 `tools/personal_labeling/collect.py register`로
등록 목록을 갱신합니다. 자세한 과정은 `tools/personal_labeling/TEAM_GUIDE.md`를 참고하세요.
Git stage는 원격 업로드가 아닙니다. 팀에 공유하려면 commit/push 및 LFS 업로드까지 필요합니다.
