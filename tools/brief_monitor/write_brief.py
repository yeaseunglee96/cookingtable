#!/usr/bin/env python3
"""S15P31E109-831·833: 관리자 대시보드 개요 글(AI 작성, 기술 블로그 글 형식)을 4시간마다 쓴다.

서버에 이미 쌓이는 숫자 파일(live/stats.json·uploads.json·state.json)에서 핵심 숫자만 골라 Claude Sonnet 5.5에 보내고,
"주어진 숫자만 써서 2~3문장"으로 받은 글을 live/brief.json에 쓴다. 대시보드 개요(#/, overview_view.js)가 이 파일을 읽는다.

- 운영 DB를 새로 읽지 않는다. 사람 이름·연락처·영상 내용은 보내지 않는다(숫자와 시각만).
- 받은 글에 입력에 없는 숫자가 하나라도 있으면 버리고 직전 글을 그대로 둔다(숫자 지어내기 방지).
- 실패해도 다시 부르지 않는다. 다음 정해진 시각(systemd 타이머)에 다시 쓴다. 호출마다 실제 토큰 사용량을 남긴다.
- API 키는 /etc/robotable-monitor/anthropic.env(관리자만 읽음)를 systemd가 환경 변수로 넘긴다. 파일에 쓰지 않는다.

    python3 write_brief.py --dry-run          # 보낼 숫자만 출력(호출 안 함)
    python3 write_brief.py                    # systemd: robotable-brief.service (robotable-brief.timer가 4시간마다)
"""
import argparse, datetime, json, os, re, sys

LIVE = os.environ.get("BRIEF_LIVE", "/var/lib/robotable-monitor/live")
OUT = os.path.join(LIVE, "brief.json")
MODEL = "claude-sonnet-5-5"
# 모집 마감(참여 페이지 안내와 같음). 마감이 바뀌면 서비스 환경 변수로 덮어쓴다
DEADLINE = os.environ.get("BRIEF_RECRUIT_DEADLINE", "2026-11-17")
KST = datetime.timezone(datetime.timedelta(hours=9))
# 달러/100만 토큰. 출처: Anthropic API 요금표(claude-api 스킬, 2026-11-03 기준) Claude Sonnet 5.5 입력 $2·출력 $10
USD_IN, USD_OUT = 2.0, 10.0

SYSTEM = """당신은 요리 영상 라벨링 서비스 팀의 관리자 대시보드 첫 화면에 실릴 짧은 '운영 현황' 글을 씁니다. 형식은 회사 기술 블로그 글입니다.
읽는 사람은 팀원과 발표를 듣는 평가자입니다. 서비스 흐름: 참여자가 요리 영상을 올리면, 팀이 직접 띄운 AI 모델이 영상을 판독해 요리 단계 구간으로 나누고, 사람이 그 결과를 확인하며 고칩니다.

글은 그림과 숫자가 주인공입니다. 문단마다 대시보드가 같은 숫자로 그림(figure)을 그려 붙이므로, 문장은 그림을 읽는 법과 의미만 짧게 말합니다.

형식(JSON 스키마를 따름):
- title: 지금 상황을 한 줄로 말하는 제목. 30자 안팎. 숫자 하나를 넣어도 됩니다.
- lede: 글 전체를 요약하는 1~2문장.
- sections: 3~4개. 각 heading(소제목, 15자 안팎)·body(1~2문장)·figure. figure는 그 문단 옆에 그릴 그림 하나입니다.
  recruit=모집(신청자·예약/정원·마감), flow=처리 흐름(업로드→판독→구간→확인), review=사람 확인(확인한 영상·고친 곳 종류), speed=처리 속도(영상 1분당 초), none=그림 없음.
  같은 figure를 두 번 쓰지 않습니다.

규칙:
- 한국어, '~습니다' 체. 마크다운·이모지·목록 기호를 쓰지 않습니다.
- 입력 JSON에 있는 숫자와 시각만 그대로 씁니다. 더하기·빼기·비율 계산을 하지 말고, 없는 숫자를 만들지 않습니다.
- 가장 중요한 것부터: 모집 진행과 마감, 처리한 영상과 구간, 사람 확인. 지난 글 이후 바뀐 값(changes_since_last)이 있으면 한 번 언급합니다.
- 판독 실패나 멈춘 수집기처럼 확인이 필요한 값은 사실대로 짧게 적습니다. 좋다/나쁘다 같은 평가나 추측은 쓰지 않습니다.
- 단위를 붙여 뜻이 분명하게 씁니다(예: 영상 10편, 구간 74개, 영상 1분당 108.3초)."""

FIGURES = ["recruit", "flow", "review", "speed", "none"]
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["title", "lede", "sections"],
    "properties": {
        "title": {"type": "string"}, "lede": {"type": "string"},
        "sections": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["heading", "body", "figure"],
            "properties": {"heading": {"type": "string"}, "body": {"type": "string"}, "figure": {"type": "string", "enum": FIGURES}}}},
    },
}


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


def parse_iso(s):
    try:
        return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def kst_text(dt):
    if not dt:
        return None
    k = dt.astimezone(KST)
    return f"{k.month}월 {k.day}일 {k.hour}시 {k.minute:02d}분"


def load(name):
    try:
        with open(os.path.join(LIVE, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def age_min(d, key, now):
    t = parse_iso(d.get(key)) if d else None
    return None if not t else int((now - t).total_seconds() // 60)


def build_facts(now):
    """Sonnet에 보낼 숫자. 키 이름은 사람이 읽어도 뜻이 통하게 한국어로 둔다."""
    st, up, sv = load("stats.json"), load("uploads.json"), load("state.json")
    k = now.astimezone(KST)
    dl = datetime.date.fromisoformat(DEADLINE)
    facts = {"기준_시각": kst_text(now), "모집_마감일": f"{dl.month}월 {dl.day}일",
             "마감까지_남은_날": (dl - k.date()).days}
    if st and st.get("ok"):
        v, s, p, r, sp = st.get("videos", {}), st.get("segments", {}), st.get("participants", {}), st.get("review", {}), st.get("speed", {})
        facts["모집"] = {"참여_신청자_수": p.get("registered"), "예약된_영상_수": p.get("planned_videos"), "모집_정원_영상_수": p.get("capacity")}
        facts["AI_판독"] = {"판독_끝난_영상_수": v.get("ok"), "판독_끝난_영상_총_분": v.get("minutes"), "판독_중_영상_수": v.get("running"),
                          "판독_실패_영상_수": v.get("unread"), "나눈_구간_수": s.get("steps"),
                          "영상_1분당_처리_초_중앙값": sp.get("median_s_per_min"),
                          "마지막_판독_끝난_시각": kst_text(parse_iso(v.get("last_finished_at")))}
        facts["사람_확인"] = {"사람이_확인을_마친_영상_수": r.get("checked"), "그대로_받아들인_영상_수": r.get("accepted"),
                          "고친_곳_수": r.get("fixes")}
        kinds = r.get("fixes_by_kind") or {}
        facts["고친_곳_종류"] = {name: kinds[k] for k, name in (("boundary_move", "경계_옮김"), ("label_change", "이름_고침"),
                                                              ("delete", "지움"), ("split", "나눔"), ("merge", "합침")) if kinds.get(k)}
        facts["모델_판_수"] = len(st.get("builds") or [])
    else:
        facts["통계_수집"] = "읽지 못함"
    # 수집기는 5초~1분마다 쓴다. 15분 넘게 멈춘 것만 알린다(몇 분 차이는 정상)
    late = {name: m for name, m in (("운영_통계", age_min(st, "generated_at", now)), ("업로드", age_min(up, "generated_at", now)),
                                     ("서버_상태", age_min(sv, "at", now))) if m is None or m > 15}
    if late:
        facts["멈춘_수집기_지연_분"] = {k: ("파일 없음" if m is None else m) for k, m in late.items()}
    if up and up.get("ok"):
        # uploads.json은 최근 20건만 담는다. 시각이 없는 줄(세션만 있고 업로드 전)은 세지 않는다
        day = [u for u in up.get("uploads", []) if (parse_iso(u.get("created_at")) or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)) > now - datetime.timedelta(hours=24)]
        facts["최근_24시간_업로드_시도_수"] = len(day)
        facts["최근_24시간_업로드_완료_수"] = sum(1 for u in day if u.get("state") == "finalized")
    return facts


def flat_numbers(o, prefix=""):
    out = {}
    if isinstance(o, dict):
        for k, v in o.items():
            out.update(flat_numbers(v, f"{prefix}{k}."))
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        out[prefix[:-1]] = o
    return out


def changes(prev_facts, facts):
    """직전 개요 이후 늘거나 준 값. 빼기는 여기(코드)에서 하고, 결과 숫자를 입력에 넣는다."""
    if not prev_facts:
        return {}
    a, b = flat_numbers(prev_facts), flat_numbers(facts)
    keep = ("모집.", "AI_판독.", "사람_확인.")
    out = {}
    for key, nv in b.items():
        ov = a.get(key)
        if key.startswith(keep) and isinstance(ov, (int, float)) and nv != ov and "중앙값" not in key:
            d = round(nv - ov, 1)
            out[key.split(".", 1)[1]] = f"+{d:g}" if d > 0 else f"{d:g}"
    return out


NUM = re.compile(r"\d+(?:\.\d+)?")


def numbers_ok(text, payload):
    allowed = set(NUM.findall(json.dumps(payload, ensure_ascii=False)))
    allowed |= {str(int(float(x))) for x in allowed}  # "108.3"이 허용이면 "108"도(반올림 표기는 막지 않는다)
    bad = [n for n in NUM.findall(text) if n not in allowed and n.rstrip("0").rstrip(".") not in allowed]
    return bad


def call_sonnet(payload):
    import anthropic  # PYTHONPATH=/opt/robotable-monitor/brief_lib (install_server.sh가 싣는 SDK)
    client = anthropic.Anthropic(max_retries=0, timeout=120.0)  # 실패해도 다시 부르지 않는다
    msg = client.beta.messages.create(
        model=MODEL, max_tokens=4000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        system=SYSTEM,
        messages=[{"role": "user", "content": "다음 숫자로 지금 현황 글을 써 주세요.\n" + json.dumps(payload, ensure_ascii=False, indent=1)}],
    )
    text = "".join(b.text for b in msg.content if b.type == "text").strip()
    try:
        article = json.loads(text) if text else None
    except ValueError:
        article = None
    u = msg.usage
    usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "usd": round(u.input_tokens / 1e6 * USD_IN + u.output_tokens / 1e6 * USD_OUT, 5)}
    return {"text": text, "article": article, "stop_reason": msg.stop_reason, "served_model": msg.model, "request_id": msg._request_id, "usage": usage}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    now = now_utc()
    prev = None
    try:
        with open(a.out, encoding="utf-8") as f:
            prev = json.load(f)
    except (OSError, ValueError):
        pass
    facts = build_facts(now)
    payload = dict(facts)
    ch = changes((prev or {}).get("facts"), facts)
    if ch:
        payload["changes_since_last"] = {"직전_개요_시각": (prev or {}).get("written_kst"), **ch}
    if a.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0
    rec = {"tried_at": now.isoformat(timespec="seconds"), "model": MODEL, "ok": False, "error": None}
    try:
        got = call_sonnet(payload)
        rec.update(served_model=got["served_model"], request_id=got["request_id"], usage=got["usage"])
        if got["stop_reason"] == "refusal":
            rec["error"] = "모델이 응답을 거절함"
        elif got["stop_reason"] == "max_tokens" or not got["article"]:
            rec["error"] = "글이 끝까지 오지 않았거나 형식이 맞지 않음"
        else:
            art = got["article"]
            art["sections"] = [x for x in art.get("sections", []) if x.get("heading") and x.get("body")][:4]
            words = " ".join([art.get("title", ""), art.get("lede", "")] + [f"{x['heading']} {x['body']}" for x in art["sections"]])
            bad = numbers_ok(words, payload)
            if bad:
                rec["error"] = f"입력에 없는 숫자({', '.join(bad[:5])})가 있어 버림"
                rec["rejected_text"] = got["text"]
            elif not art["sections"]:
                rec["error"] = "문단이 없음"
            else:
                rec.update(ok=True, text=art.get("lede", ""), article=art)
    except Exception as e:  # noqa: BLE001 — 어떤 실패든 직전 글을 지키고 이유만 남긴다
        rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    keep = prev if (prev and prev.get("text")) else {}
    out = {
        "text": rec["text"] if rec["ok"] else keep.get("text"),
        # S15P31E109-833: 블로그 글 형식(제목·리드·문단별 그림). 예전 판(text만)이면 화면은 text를 리드로 보여 준다
        "article": rec.get("article") if rec["ok"] else keep.get("article"),
        "written_at": rec["tried_at"] if rec["ok"] else keep.get("written_at"),
        "written_kst": kst_text(now) if rec["ok"] else keep.get("written_kst"),
        "model": MODEL, "served_model": rec.get("served_model") if rec["ok"] else keep.get("served_model"),
        "facts": facts if rec["ok"] else keep.get("facts"),
        "changes": ch if rec["ok"] else keep.get("changes"),
        "last_try": rec,
        "calls_total": (prev or {}).get("calls_total", 0) + (1 if "usage" in rec else 0),
        "usd_total": round((prev or {}).get("usd_total", 0) + rec.get("usage", {}).get("usd", 0), 5),
        "schedule": "4시간마다(한국 시각 0·4·8·12·16·20시)",
    }
    rec.pop("article", None)  # last_try에는 글을 두 번 담지 않는다(out["article"]에 이미 있음)
    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, a.out)
    print(("ok " if rec["ok"] else "keep-previous ") + json.dumps({k: rec.get(k) for k in ("error", "usage", "served_model")}, ensure_ascii=False))
    return 0 if rec["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
