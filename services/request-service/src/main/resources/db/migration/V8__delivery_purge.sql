-- S15P31E109-562: 학습 동의 영상을 로보터블에 전달한 뒤(또는 동의 철회 때) 서버 사본을 지울 수 있게 한다. 기존 V1~V7과 행은 바꾸지 않는다.
-- 파일은 지우되 행(소유자·sha256·크기)은 "언제 지웠는가"의 근거로 남기고, purged_at 이 있으면 새 업로드·요청·조각 쓰기·전달에 쓸 수 없다.
-- 사람당·전체 누적 상한(UploadSessions.create)은 지운 업로드를 세지 않는다.
ALTER TABLE robotable_service.upload_session ADD COLUMN purged_at timestamptz;
ALTER TABLE robotable_service.media_input ADD COLUMN purged_at timestamptz;
