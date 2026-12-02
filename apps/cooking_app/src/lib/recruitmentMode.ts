// 이 앱 빌드는 모집 평가용이다. 기존 학습 이력과 철회 경로는 보존한다.
export const RECRUITMENT_EVALUATION_MODE = true;
export const newTrainingAllowed = (mode = RECRUITMENT_EVALUATION_MODE) => !mode;
// S15P31E109-923: every new record is used for training (no question, no switch); the arguments stay for the callers
export const draftTrainingDefault = (_saved?: boolean | null, _mode = RECRUITMENT_EVALUATION_MODE) => true;
