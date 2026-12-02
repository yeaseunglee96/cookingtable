"""S15P31E109-910의 고정 코드 읽기 자료를 생성한다 (영상 보기·단계별 보기 열 때 버벅임 줄이기와 따라 찍기 자동 진행).

코드 조각은 `git show <커밋>:<경로>`의 바이트(= 커밋에 고정된 원본)의 SHA-256과 줄 범위로 고정한다. 체크아웃 파일의 줄바꿈이
다른 PC에서 달라도(CRLF/LF) 서버가 같은 커밋에서 같은 바이트를 찾아 보여 준다.

    python tools/code_reader/generate_910.py <코드가 들어 있는 커밋>      # 생략하면 HEAD
"""
import hashlib
import json
import subprocess
import sys

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-910"
COOK = "apps/cooking_app/src/app/cook/[key].tsx"
WATCH = "apps/cooking_app/src/app/watch/[key].tsx"
LIB = "apps/cooking_app/src/lib/"
COMP = "apps/cooking_app/src/components/"

# (id, 제목, 경로, 시작 표지, 끝 표지(포함), 끝 표지 뒤로 더 가져올 줄 수, 쉬운 설명, 입력, 출력, 변경 이유, 이해 질문, 답)
PARTS = [
    ("open", "화면이 처음 열릴 때 하는 일", COOK, "const c = useMemo(() => cardByKey(key), [cardByKey, key]);",
     "const [camPerm, askCam] = useCameraPermissions({ get: following });", 0,
     "단계별 보기(Cook)가 열리면 카드를 useMemo로 한 번만 찾고(cardByKey는 모든 기록의 카드를 만들어 본 뒤 하나를 고르므로 그릴 때마다 부르면 비싸다), useSettled()로 '화면이 다 들어왔는가'를 묻는다. 아직 false라서 첫 그림에는 플레이어도 카메라도 없다. range는 단계가 같으면 같은 객체를 돌려주고, 카메라 권한은 따라 찍기(following)일 때만 읽는다.",
     "라우트 값 key·follow, 앱 상태의 cardByKey", "첫 그림에 쓸 card·step·range, settled=false, (따라 찍기일 때만) 카메라 권한 상태",
     "화면이 밀려 들어오는 동안 메인 스레드가 하는 일을 줄이려는 것이다. 얼마나 줄었는지는 실기기 재측정 전이라 이 자료에 수치가 없다.",
     "첫 그림에서 네이티브 플레이어는 만들어지나요?", "아니요. settled가 false인 동안 Player에 hold가 가서 빈 상자만 그려진다. 다음 단계들이 그 이유를 따라간다."),
    ("hook", "'다 들어왔다'를 알려 주는 훅", LIB + "usesettled.ts", "export function useSettled(): boolean {", "  return settled;", 1,
     "useSettled는 순수 규칙 whenSettled에 진짜 navigator의 transitionEnd(나가는 화면의 closing=true 이벤트는 무시), requestAnimationFrame, setTimeout을 넘기고, 끝나면 상태를 true로 바꾼다. 한 번 true가 되면 그대로다. navigation 객체가 바뀌어도 기다림을 처음부터 다시 하지 않도록 ref로 들고 있고, 웹은 전환 이벤트가 없어 한 프레임 뒤다.",
     "화면의 navigation 객체, 플랫폼", "settled 불리언 (false → true, 한 번)",
     "전환이 끝났는지 아는 것은 네이티브 스택의 이벤트뿐이다. 훅은 그 이벤트와 시계를 순수 규칙에 이어 주는 얇은 층이라 시험은 규칙에서 한다.",
     "화면을 떠나는 전환의 transitionEnd도 settled를 true로 만드나요?", "아니요. closing이 true인 이벤트는 건너뛰고, 들어오는 전환의 끝만 센다."),
    ("settle", "한 번만, 늦어도 0.7초 안에 부르는 규칙", LIB + "settle.ts", "export function whenSettled(", "  return stop;", 1,
     "whenSettled는 전환이 끝나고 한 프레임 뒤, 또는 그 이벤트가 안 오더라도 SETTLE_MAX_MS(0.7초) 뒤, 먼저 오는 쪽에서 done을 한 번 부른다. 전환 이벤트가 없으면(웹) 한 프레임 뒤다. 이미 끝난 뒤에 늦게 온 이벤트·타이머·프레임은 over 깃발로 무시하고, 돌려주는 stop을 부르면 기다리던 것을 모두 취소하고 done은 오지 않는다.",
     "전환 이벤트·프레임·타이머를 감싼 io, done 함수, 최대 대기 시간", "done 호출 한 번 (또는 취소)",
     "RN 0.88에서는 InteractionManager가 core에서 빠졌다. 그래서 전환 끝 이벤트를 쓰되, 이벤트가 끝내 안 와도 영상이 영영 안 뜨는 일이 없게 시간 상한을 둔다.",
     "전환 이벤트가 끝내 오지 않으면 어떻게 되나요?", "0.7초 뒤에 같은 done이 불린다. 이벤트가 먼저 오면 타이머는 취소되어 done은 한 번만 불린다."),
    ("hold", "플레이어를 붙잡아 두는 껍데기", COMP + "Player.tsx", "export const Player = memo(function Player(props: Props) {", "  return <PlayerBody {...props} />;", 1,
     "Player는 memo로 감싼 껍데기다. hold이면 영상 상자(같은 style)만 그리고, 풀리면 예전 그대로인 PlayerBody를 그린다. 네이티브 플레이어는 PlayerBody 안의 useVideoPlayer가 만들므로 hold인 동안은 만들어지지 않는다. 상자의 style이 같아서 영상이 붙을 때 화면이 움직이지 않는다. memo라서 부모가 같은 값으로 다시 그려도 플레이어는 다시 그려지지 않는다.",
     "Player의 props (hold 포함)", "hold: 빈 상자 / 아니면 PlayerBody",
     "다른 화면(단계 확인·숏폼 미리보기)은 hold를 주지 않아 동작이 같고, 본문을 고치지 않아 다른 변경과 겹치는 곳이 작다.",
     "부모가 range를 매번 새 객체로 넘기면 memo가 도움이 되나요?", "아니요. 값이 같아도 새 객체는 바뀐 것으로 보여 다시 그려진다. 그래서 단계별 보기는 range를 useMemo로 같은 객체로 넘긴다."),
    ("rules", "언제 돌고, 눌렀을 때와 단계 시간이 끝났을 때 무엇을 하나", LIB + "cookflow.ts", "export function shouldRun(i: RunInput): boolean {",
     "  return i + 1 < count ? { step: i + 1, stop: false } : { step: i, stop: true };", 1,
     "shouldRun은 타이머와 영상이 지금 도는지 정한다. 화면이 들어오기 전과 사람이 멈춘 뒤(wish=stop)에는 안 돈다. 사람이 이어서(go)를 누르면 카메라를 기다리지 않고 돈다. 아무것도 안 눌렀으면 단계별 보기는 바로, 따라 찍기는 녹화가 시작됐거나 카메라가 거절됐을 때 돈다. tapped는 누름이 말하는 것(돌면 멈춤, 아니면 이어서), afterStepEnds는 단계 시간이 끝났을 때 다음 단계로 가라, 마지막이면 멈추라고 말한다.",
     "settled, following, recording, cameraDenied, wish, 지금 단계 번호와 단계 수", "돌아야 하는가, 'starting/running/stopped', 누름의 뜻, 다음 단계와 멈출지 여부",
     "단계가 알아서 넘어가는 규칙을 화면 코드에서 떼어 순수 함수로 두면 한 판을 통째로 모의해 시험할 수 있다(tests/cookflow.test.ts).",
     "마지막 단계의 시간이 끝나면 어떻게 되나요?", "다음 단계가 없어서 그 단계에 머물고 멈춘다(stop: true). 누르면 그 단계를 처음부터 다시 돈다."),
    ("timer", "단계 타이머: 자기 칸만 다시 그리는 시계", COMP + "StepTimer.tsx", "export function StepTimer(", "  }, [running]);", 0,
     "StepTimer는 남은 초(clock)를 자기 안에 두고 1초마다 줄여 자기 칸만 다시 그린다. 시간이 끝난 바로 그 틱에서만(ended && !was.ended) 화면에 onEnd를 알린다. 화면이 새 onEnd 함수를 줘도 interval을 다시 만들지 않으려고 ref로 최신 함수를 읽는다. running이 false이면 interval이 없다. 끝난 카운트다운을 이어서 돌리면 그 단계 처음부터 센다.",
     "total(그 단계의 초), running, onEnd", "화면에 그려지는 남은 시간, 단계 시간이 끝났을 때 onEnd 한 번",
     "남은 초가 화면(Cook)의 상태일 때는 1초마다 화면 전체와 영상 플레이어가 다시 그려졌다. 세는 일을 이 컴포넌트가 가져가 화면은 시간이 끝났을 때만 알림을 받는다.",
     "타이머가 0:00이 된 뒤 사람이 이어서를 누르면 어떻게 되나요?", "끝난 카운트다운은 그 단계 처음부터 다시 센다(countdownResume). 전에는 0:00에 멈춘 채였다."),
    ("run", "화면이 규칙을 쓰는 곳", COOK, "const flow = { settled, following, recording,", "const toggle = () => setWish(tapped(running));", 0,
     "화면은 값 묶음(flow)으로 shouldRun·runState를 부르고, 그 결과 running이 Player의 playing과 StepTimer의 running이 된다(-884: 타이머가 영상 재생을 정한다). toggle은 누름을 wish로 바꾼다.",
     "settled, following, recording, 카메라 권한의 status, wish", "running(돌고 있는가), run('starting'|'running'|'stopped'), toggle 함수",
     "버튼 상태(running)를 따로 두지 않고 규칙에서 얻으면 '언제 저절로 시작하는가'가 한 곳에 모인다.",
     "카메라 권한을 거절한 따라 찍기는 어떻게 되나요?", "cameraDenied가 true라 녹화를 기다리지 않고 단계가 돈다. 사람이 먼저 누르면(go) 카메라가 아직이어도 돈다."),
    ("end", "단계 시간이 끝났을 때", COOK, "const stepEnded = useCallback(() => {", "}, [i, count]);", 0,
     "StepTimer가 시간이 끝났다고 알리면 휴대폰이 진동하고, afterStepEnds가 말한 다음 단계로 간다(setI). 마지막이면 wish를 stop으로 바꿔 멈춘다. 돌고 있다는 사실은 그대로라 새 단계도 이어서 돈다. 단계가 바뀌면 StepTimer는 key={i}로 새로 만들어져 그 단계 시간부터 센다.",
     "StepTimer의 onEnd 알림, 지금 단계 번호 i와 단계 수 count", "진동, 새 단계 번호, (마지막이면) wish=stop",
     "전에는 시간이 끝나면 타이머만 멈췄고 사람이 단계마다 다시 눌러야 했다.",
     "단계를 이전·다음 단계 버튼으로 바꾸면 멈춘 상태가 풀리나요?", "아니요. wish는 그대로라 멈춘 채 단계만 바뀐다. 돌고 있었다면 새 단계도 돈다."),
    ("tap", "화면 어디를 눌러도 멈추고 이어지는 눌림 영역", COOK, "<Pressable style={st.tap} onPress={toggle} accessible={false}>",
     "{!last ? <Text style={st.next} numberOfLines={1}>", 1,
     "영상 상자·단계 글·타이머를 하나의 Pressable(st.tap)이 감싸서 어디를 눌러도 toggle이 불린다. 소리 버튼과 타이머 칸은 자기 Pressable이라 자기 일을 하고, 이전·다음 단계·닫기는 이 영역 밖이다. 영상 위 안내와 재생 표시는 pointerEvents=\"none\"이라 오른쪽 위 소리 버튼을 가리지 않는다. 이 영역은 화면 읽기 프로그램에게 묶음으로 잡히지 않는다(accessible={false}).",
     "사람의 누름", "wish 변경(stop 또는 go) → running 변경 → 영상과 타이머가 같이 멈추거나 이어짐",
     "휴대폰을 세워 두고 손이 바쁜 요리 중에 작은 버튼을 겨냥하지 않아도 되게 한다(팀원 QA 11/17).",
     "멈춘 영상 위의 재생 표시에 pointerEvents=\"none\"이 없으면 어떤 일이 생기나요?", "그 표시가 영상 전체를 덮어 오른쪽 위 소리 버튼이 눌리지 않는다."),
    ("watch", "영상 보기: 시간 대신 지금 단계 번호만 보관", WATCH, "const steps = c?.steps ?? NO_STEPS;", "const now = at ?? stepAt(c.steps, 0);", 0,
     "영상 보기는 플레이어가 0.5초마다 알려 주는 시간을 보관하지 않고, 그 시간이 어느 단계에 드는지(lookAfterReport)만 상태로 둔다. 시간이 보고 있던 단계 안이면 이전 값을 그대로 돌려줘 React가 화면을 다시 그리지 않는다. 아직 아무 보고도 없을 때(null)는 첫 단계로 본다. 그래서 단계 줄과 사진은 단계가 바뀔 때만 다시 그려진다.",
     "플레이어의 시간 보고 onTime(t), 카드의 단계 목록", "지금 강조할 단계 번호(now)",
     "전에는 시간을 그대로 상태로 두어 0.5초마다 단계 줄과 사진 전체가 다시 그려졌다.",
     "시간을 그대로 상태로 두면 어떤 일이 생기나요?", "시간이 바뀔 때마다(0.5초마다) 화면 전체가 다시 그려진다."),
    ("look", "같은 단계면 값을 바꾸지 않는 규칙", LIB + "playjump.ts", "export function lookAfterReport(", "  return next === (prev ?? stepAt(steps, 0)) ? prev : next;", 1,
     "lookAfterReport는 새 시간이 어느 단계에 드는지(stepAt)를 구해, 이미 보관한 단계와 같으면 보관한 값(prev) 자체를 돌려준다. 같은 값으로 set한 상태는 화면을 다시 그리지 않는다. 단계 사이 빈틈은 -1(강조 없음)이다.",
     "이전에 보관한 값(null이면 첫 단계), 단계 목록, 새 시간 t", "같은 단계면 prev, 아니면 새 단계 번호",
     "첫 보고에서도 화면이 한 번 더 그려지던 것을 없앤다(null과 0을 같은 첫 단계로 본다).",
     "아직 보고가 없는 null 상태에서 첫 단계 안의 시간이 오면 값이 바뀌나요?", "아니요. null이 첫 단계와 같다고 보고 null 그대로 돌려주므로 화면을 다시 그리지 않는다."),
]
EDGES = [
    ("open", "hook", "calls", ["open", "hook"], "화면이 useSettled()를 불러 settled를 받는다."),
    ("hook", "settle", "calls", ["hook", "settle"], "훅이 whenSettled에 진짜 전환 이벤트·프레임·타이머를 넘긴다."),
    ("open", "hold", "data_flow", ["tap", "hold"], "settled가 hold={!settled}로 Player에 가 플레이어 생성을 미룬다."),
    ("run", "rules", "calls", ["run", "rules"], "화면이 shouldRun·runState·tapped를 부른다."),
    ("timer", "end", "data_flow", ["timer", "end"], "StepTimer의 onEnd가 화면의 stepEnded로 이어진다."),
    ("end", "rules", "calls", ["end", "rules"], "stepEnded가 afterStepEnds로 다음 단계를 정한다."),
    ("tap", "run", "data_flow", ["tap", "run"], "눌림 영역의 onPress가 toggle을 불러 wish를 바꾼다."),
    ("watch", "look", "calls", ["watch", "look"], "영상 보기가 onTime 안에서 lookAfterReport로 단계 번호를 갱신한다."),
]
READING = ["open", "hook", "settle", "hold", "rules", "run", "timer", "end", "tap", "watch", "look"]


def blob(commit, path):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{path}"], check=True, capture_output=True).stdout


def locate(lines, start_mark, end_mark, extra):
    start = next(i for i, line in enumerate(lines, 1) if start_mark in line)
    end = next(i for i, line in enumerate(lines[start - 1:], start) if end_mark in line)
    return start, min(end + extra, len(lines))


def main():
    rev = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", rev], text=True).strip()
    paths = sorted({p[2] for p in PARTS})
    # `[key].tsx` would be read as a glob in a pathspec; :(literal) takes the names as they are
    dirty = subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain", "--", *[f":(literal){p}" for p in paths]], text=True).strip()
    if dirty:
        raise SystemExit("고정할 파일에 커밋하지 않은 변경이 있습니다:\n" + dirty)
    by_id = {p[0]: p for p in PARTS}
    sources, steps = {}, []
    for n, sid in enumerate(READING, 1):
        _, title, path, start_mark, end_mark, extra, why, input_, output, reason, question, answer = by_id[sid]
        raw = blob(commit, path)
        start, end = locate(raw.decode("utf-8").splitlines(), start_mark, end_mark, extra)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start, "end_line": end, "commit": commit}
        steps.append({"id": sid, "title": f"{n}. {title}", "source_ids": [sid], "explanation": why, "input": input_, "output": output,
                      "reason": reason, "question": question, "answer": answer,
                      "next": [READING[n]] if n < len(READING) else []})
    edges = [{"from": a, "to": b, "kind": kind, "source_ids": ids, "explanation": text} for a, b, kind, ids, text in EDGES]
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {
        "schema_version": "1.0", "id": KEY,
        "title": "영상 보기·단계별 보기를 열 때 하는 일을 미루고 줄이며, 따라 찍기·단계별 보기가 알아서 다음 단계로 넘어가는 길",
        "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
        "issues": [{"key": KEY, "url": f"https://ssafy.atlassian.net/browse/{KEY}", "relation": "implements"}],
        "snapshot": {"head": commit, "dirty": False, "digest": digest, "mode": "commit-blob-hashes"},
        "sources": sources, "steps": steps, "edges": edges,
        "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
        "limitations": [
            "코드를 읽고 쓴 정적 설명이다. 프레임 수치(gfxinfo)는 이 자료에 없다. 줄어들었는지는 갤럭시 S22에서 같은 순서로 다시 재어 본다(재측정 전).",
            "화면은 가짜 네이티브 모듈 위의 일회용 렌더 시험(저장소에 없음)과 순수 규칙의 단위 시험(tests/settle·cookflow·cookauto·watchjank)으로만 돌려 보았다. 실제 휴대폰에서 관측한 것은 없다.",
            "눌림 전달(소리 버튼과 안쪽 Pressable이 바깥 눌림 영역보다 먼저 받는지)과 글자 크기 1.3배에서의 안내 문구 모양은 기기 확인이 남았다.",
            "S15P31E109-907이 같은 화면 파일을 고치므로 병합 순서에 따라 줄 번호가 달라질 수 있다. 소스 파일이 바뀌면 고정 커밋의 원본을 읽는다. 읽음 표시는 승인이나 완료를 뜻하지 않는다.",
        ],
    }
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, commit[:10], digest)


if __name__ == "__main__":
    main()
