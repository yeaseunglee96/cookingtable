// S15P31E109-938 (QA 11/17): what a record of mine with no video on this phone says. It used to say "다른 휴대폰에서 가져온 기록이에요. 영상은 찍은 휴대폰에
// 있어요" for every record brought back from the server (`restored`), but a record filmed on this very phone comes back the same way after a logout wiped its
// video (S15P31E109-936 wipeForLogout). The app cannot tell the two apart, so the words say only what is so, not why.
export const NO_VIDEO_TITLE = "이 휴대폰에는 영상이 없어요";
export const NO_VIDEO_WHY = "단계와 레시피는 그대로예요.";
export const NO_VIDEO_NOTE = `${NO_VIDEO_TITLE}. ${NO_VIDEO_WHY}`;
