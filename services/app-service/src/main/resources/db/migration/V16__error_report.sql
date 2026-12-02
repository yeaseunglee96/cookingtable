-- 오류 리포트 (S15P31E109-537): 생성(숏폼·카드·게시물·단계 읽기·게시)이 실패하면 무엇이·언제·왜 실패했는지 한 줄씩 남긴다.
-- 관리자 대시보드가 같은 오류끼리 묶어(fingerprint) 보고 처리 상태를 적는다.
-- 사람을 알아볼 값(사용자 id, 닉네임, 토큰)은 넣지 않는다. record_id 는 앱이 만든 기록 id 로, 어느 영상에서 났는지 찾는 데만 쓴다.
CREATE TABLE app_service.error_report (
    id           bigserial PRIMARY KEY,
    occurred_at  timestamptz NOT NULL DEFAULT now(),
    source       text NOT NULL CHECK (source IN ('server', 'app')),   -- server = 서버가 요청을 처리하다 잡은 것, app = 앱이 보내 온 것
    feature      text NOT NULL CHECK (feature IN ('short', 'card', 'post', 'read', 'publish', 'other')),
    stage        text NOT NULL,          -- server: "POST /api/app/v1/publish/short", app: 앱이 적은 위치(예: short.render)
    record_id    text,                   -- 어느 기록(영상)에서 났는지. 모르면 비움
    http_status  integer,                -- 사용자에게 나간(또는 앱이 받은) 응답 코드
    error_class  text,                   -- 예외 종류
    message      text NOT NULL,          -- 오류 메시지(500자까지)
    location     text,                   -- 코드 위치(파일.메서드:줄)
    app_version  text,
    platform     text,
    fingerprint  text NOT NULL           -- 같은 오류를 묶는 값: 출처·기능·단계·응답 코드·예외 종류·코드 위치
);
CREATE INDEX error_report_fingerprint ON app_service.error_report (fingerprint, occurred_at DESC);
CREATE INDEX error_report_time ON app_service.error_report (occurred_at DESC);

-- 묶음마다 개발자가 적는 처리 상태. 줄이 없으면 new(새 오류)다.
CREATE TABLE app_service.error_group (
    fingerprint  text PRIMARY KEY,
    status       text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'seen', 'fixed')),
    note         text NOT NULL DEFAULT '',
    status_at    timestamptz NOT NULL DEFAULT now()   -- fixed 로 바꾼 뒤에 또 나면 "다시 발생"으로 보여 준다
);
