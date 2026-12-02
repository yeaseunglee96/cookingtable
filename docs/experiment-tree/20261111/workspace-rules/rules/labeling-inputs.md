> **사본입니다.** 원본은 작업 폴더의 `rules/labeling-inputs.md`(이 PC `C:/Users/SSAFY/Desktop/robotable_hj_workspace/rules/labeling-inputs.md`)이고, 2026-11-11 12:12(한국 시간)에 복사했습니다. 작업 폴더는 Git 저장소가 아니어서 다른 PC에 원본이 없을 수 있어 두었습니다. 원본이 있으면 원본이 맞습니다.

# Human-reviewed labeling inputs

- In the current cooking-video S1 work, use only existing segments whose individual human-review checkbox is explicitly set (`reviewed: true` in the exported review JSON). Read and preserve that state; do not infer it from an author's name, an overall completion flag, AI provenance, or a general answer in chat. Do not modify checkboxes to enlarge the training set.
- Keep historical AI processing metadata and current review flags distinct. Keep different authors' references separate, and avoid counting a superseded same-author export as an independent annotation. Report unchecked or ambiguous material with the exact video OID and label path so the user can inspect it.

