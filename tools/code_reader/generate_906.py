"""S15P31E109-906(팀원 QA: 숏폼 유지·촬영 화면 문구·분석 실패 이유)의 고정 코드 읽기 자료를 생성한다.

사용: 코드 변경을 커밋한 뒤 tools/code_reader 에서 `python generate_906.py`. 각 조각은 그 커밋(HEAD)의 파일 전체 바이트 SHA-256 과 줄 범위로 고정된다
(줄 범위는 표지 문구를 찾아 정하므로 코드가 조금 움직여도 다시 만들면 맞는다). count 가 None 이면 표지 줄의 중괄호가 닫힐 때까지다.
"""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-906"
APP = "apps/cooking_app/"
SRC = APP + "src/"
TESTS = APP + "tests/"

# 조각: id -> (경로, 시작 줄을 찾을 문구, 줄 수 또는 None)
SOURCES = {
    "store-wire": (SRC + "lib/shortJobStore.ts", "const isServerShort = ", 4),
    "kept-text": (SRC + "lib/shortJob.ts", "export function keptText<R>", None),
    "keep-fn": (SRC + "lib/shortJob.ts", "export function keepShortJobs<R>", None),
    "take-kept": (SRC + "lib/shortJob.ts", "export function takeKept<R>", None),
    "restore-fn": (SRC + "lib/shortJob.ts", "    restore(j) {", 5),
    "line-stopped": (SRC + "lib/shortJob.ts", "if (j.end.interrupted)", 1),
    "progress-fn": (SRC + "lib/shortJob.ts", "export function shortProgress(detail: string): number {", None),
    "card-pct": (SRC + "components/ShortJobCard.tsx", "const pct = job.end ? 0", 1),
    "card-bar": (SRC + "components/ShortJobCard.tsx", "{!job.end ? <View style={st.track}", 1),
    "card-style": (SRC + "components/ShortJobCard.tsx", "track: { height: 8", 2),
    "poll-const": (SRC + "app/analysis-status.tsx", "const POLL_MS = 5000;", 1),
    "poll-start": (SRC + "app/analysis-status.tsx", "const start=()=>{ if(!timer)", 1),
    "failed-id": (SRC + "app/analysis-status.tsx", "const failedId=", 14),
    "view-failed": (SRC + "lib/durableAnalysis.ts", 'case "failed": {', None),
    "too-long": (SRC + "lib/analysisfail.ts", "const tooLong = ", None),
    "fail-text": (SRC + "lib/analysisfail.ts", "export function failureText(", None),
    "caps-fn": (SRC + "lib/analysisTransport.ts", "export async function recipeStepsCaps(", None),
    "avail-fn": (SRC + "lib/analysisTransport.ts", "export async function recipeStepsAvailable(", None),
    "send-check": (SRC + "lib/sendOriginal.ts", "if (!await recipeStepsAvailable(owner, o.duration))", 1),
    "web-send": (SRC + "app/send.tsx", 'if ((e as { kind?: unknown } | null)?.kind === "limit") {', None),
    "capture-note": (SRC + "app/capture.tsx", "<View style={{ gap: 4 }}>", 4),
    "capture-bar": (SRC + "app/capture.tsx", '<BackBar title="촬영 준비"', 1),
    "spot-note": (SRC + "lib/capturespot.ts", "export const SPOT_NOTE", 1),
    "spot-board": (SRC + "lib/capturespot.ts", 'board: { label: "도마 앞"', 2),
    "test-keep": (TESTS + "shortJob.test.ts", 'test("906: the job kept from before the app was closed', None),
    "test-fail": (TESTS + "analysisview.test.ts", 'test("906: a failed analysis of a video longer than the server verified', None),
    "test-long": (TESTS + "recipeanalysis.test.ts", 'test("906: a video longer than the server verified is refused as too long', None),
    "test-capture": (TESTS + "capturespot.test.ts", 'test("906: 촬영 준비 says under its title', None),
}

# 단계: id, 제목, 조각들, 설명, 입력, 출력, 변경 이유, 이해 질문, 해설, 다음 단계
STEPS = [
    ("keep", "숏폼 작업이 휴대폰 저장소에도 적힌다 (QA 1번)",
     ["store-wire", "kept-text", "keep-fn"],
     "shortJobStore.ts 는 앱의 숏폼 작업 저장소(shortJobs) 하나를 만들고 바로 keepShortJobs(shortJobs, AsyncStorage, isServerShort) 를 부릅니다. 홈 화면이 이 파일을 처음 불러올 때 실행됩니다. "
     "keepShortJobs 는 저장소를 구독해 작업이 바뀔 때마다(시작·끝·본 표시·지움) keptText 로 만든 글을 AsyncStorage 의 한 키(recipick-short-job-v1)에 씁니다. "
     "글에서 진행 줄(detail)을 비우므로 올리는 중 퍼센트가 바뀔 때마다 쓰지는 않습니다. 쓰기는 한 줄로 이어서 마지막 상태가 남고, 저장소가 실패해도 사용자에게는 아무 일도 없습니다.",
     "shortJobs 의 변화(start·finish·seen·clear)", "AsyncStorage 의 키 하나에 든 작업 한 개",
     "QA: 앱을 완전히 종료하면 메모리에만 있던 작업이 사라져 홈 카드도 같이 사라졌습니다. AI 단계 나누기는 서버가 주소를 갖고 있어 다시 켜도 남지만, 숏폼은 저장된 것이 없었습니다.",
     "올리는 중 퍼센트가 바뀔 때마다 저장하나요?",
     "아닙니다. keptText 가 detail 을 비운 글을 만들고 keepShortJobs 는 지난번과 같은 글이면 쓰지 않습니다(tests/shortJob.test.ts 의 '진행 줄은 쓰지 않는다' 시험).", ["restore"]),
    ("restore", "다시 켜면 끝난 것은 그대로, 만들던 것은 '멈췄어요'로 돌아온다",
     ["take-kept", "restore-fn", "line-stopped", "test-keep"],
     "keepShortJobs 는 시작할 때 저장된 글을 읽어 takeKept 로 되살릴 작업을 정합니다. 읽은 글은 믿지 않고 모든 칸을 검사해 모양이 틀리면 없는 것으로 봅니다. "
     "끝난 숏폼(done)은 3일, 실패한 숏폼은 홈 카드가 보이는 6시간 동안만 그대로 되살립니다. 만들던 숏폼(end 없음)은 되살려도 이어 갈 실행이 없으므로, 앱이 닫혀서 멈췄다는 글이 든 '멈춘' 숏폼(interrupted)으로 바꿉니다. "
     "restore 는 저장소가 비었을 때만 받아서 그 사이 새로 시작한 숏폼을 덮지 않고, 저장소를 읽기 전에는 아무것도 쓰거나 지우지 않습니다. 홈 카드의 shortLine 은 interrupted 면 '앱이 닫혀서 멈췄어요. 눌러서 다시 만들어 주세요'라고 말합니다.",
     "저장된 글, 지금 시각", "저장소에 들어온 작업(없으면 비어 있음)",
     "숏폼은 서버가 요청 하나(POST /publish/short)의 응답으로 결과를 돌려주고, 나중에 물을 작업 번호나 상태 주소가 없습니다. 앱이 닫히면 media_id 를 잃어 서버에서 다시 찾을 수 없습니다. 그래서 '서버 상태를 다시 조회'하는 대신, 끝난 결과는 저장해 두었다가 되돌리고 만들던 것은 멈춘 것으로 돌려 사용자가 다시 만들게 했습니다.",
     "만들던 숏폼을 서버에서 다시 찾아 이어 가나요?",
     "아닙니다. 서버 변경 없이는 이어 갈 수 없습니다. 후속으로 서버가 작업 번호를 받고 상태 조회를 주는 방법이 필요하며 이 변경에는 없습니다.", ["bar"]),
    ("bar", "홈 카드의 진행 막대는 곧게 왼쪽에서 오른쪽으로 찬다 (QA 2번)",
     ["progress-fn", "card-pct", "card-bar", "card-style"],
     "shortProgress 는 renderShort 가 남기는 진행 줄을 읽어 0~1 을 돌려줍니다(shortPhase 와 같은 글을 읽습니다). 준비 3%, 움직이는 장면 찾기 6%, 장면 뽑기 10~50%(단계 수로), 올리기 50~88%(줄의 퍼센트로), 서버가 만드는 동안 92% 입니다. 줄이 앞으로만 가므로 막대는 뒤로 가지 않습니다. "
     "ShortJobCard 는 만드는 중일 때만 트랙(회색 8px) 안에 채움(주황)의 width 를 `${pct}%` 로 그립니다. 도는 그림(StageArt)은 그대로이고 막대와 따로입니다. 화면 읽기 프로그램에는 카드 이름에 퍼센트를 넣고 막대는 가립니다.",
     "진행 줄(예: '올리는 중… 37%')", "0~100 의 퍼센트와 그 너비의 막대",
     "카드에는 진행이 얼마나 왔는지 말해 주는 곧은 막대가 없고, 도는 그림만 있었습니다(QA: 곡선·대각선처럼 보임). 제품 그림을 일부러 새로 만들지 않고 가장 단순한 모양으로 했습니다.",
     "서버가 만드는 20~40초 동안 막대가 92%에서 멈추는데요?",
     "서버가 진행 숫자를 주지 않아서 일부러 92%에 두었고, 제목 아래 'n초 지났어요'가 1초마다 올라 일이 계속되고 있음을 보여 줍니다.", ["poll"]),
    ("poll", "'상태 새로고침' 버튼은 숏폼 카드가 아니라 영상 분석 상태 화면에 있었다 (QA 3번)",
     ["poll-const", "poll-start", "failed-id"],
     "숏폼 카드에는 이 버튼이 없고 카드는 저장소를 읽기만 합니다. 같은 이름의 버튼은 영상 분석 상태 화면(analysis-status.tsx) 하나에만 있었고 그 화면은 이미 15초마다 상태를 다시 물었습니다. "
     "버튼을 지우고 간격을 5초(POLL_MS)로 줄였습니다. 화면이 앞에 있고 앱이 켜진 동안만 묻고, 앱이 앞으로 돌아오면 바로 한 번 더 묻습니다. 분석이 끝난 뒤(단계 결과 준비·실패·취소)에는 settled 로 더 묻지 않고, 다시 시도하면 다시 묻기 시작합니다.",
     "AppState(앞/뒤), 분석 상태 화면의 시간", "같은 요청 주소로 서버 상태를 다시 읽은 결과",
     "눌러야만 갱신되는 것처럼 보이는 버튼은 군더더기입니다. 자동으로 갱신되므로 없애고, 실패 안내의 '새로고침하면…' 문구도 '자동으로 다시 확인해요'로 바꿨습니다.",
     "연결이 끊긴 채 이 화면에 있으면 어떻게 되나요?",
     "오류 문구가 '연결되면 같은 요청으로 상태를 자동으로 다시 확인해요'로 보이고 5초마다 다시 시도합니다.", ["capture"]),
    ("capture", "촬영 준비: 위치는 촬영 팁일 뿐이고 '약 1분'은 없앴다 (QA 4·5번)",
     ["capture-note", "capture-bar", "spot-note", "spot-board", "test-capture"],
     "제목 '어디에 휴대폰을 둘까요?' 아래에 SPOT_NOTE('어디에 휴대폰을 둘지 고르면 촬영 팁을 보여 드려요. 꼭 그 자리에서 찍지 않아도 돼요.')를 한 줄 더 놓았습니다. "
     "세 칸 아래 글도 위치가 아니라 보이는 것을 말하게 맞춰 '썰기 위주'를 '도마가 잘 보여요'로 바꿨습니다. 위치를 고르는 동작(chooseSpot: 이 화면에 기억하고 다음에도 쓰기)과 점선 틀·기록에 남는 위치 메모는 그대로입니다. "
     "BackBar 오른쪽의 '약 1분'은 무엇이 1분인지 알 수 없어서 지웠습니다.",
     "사람의 위치 선택", "제목 아래 안내와 점선 틀, 그리고 그대로인 녹화",
     "QA: '도마 앞'을 고르면 꼭 거기서만 찍어야 하는 줄 알았다는 의견과 '약 1분'이 헷갈린다는 의견. 동작은 바꾸지 않고 말만 바로잡았습니다.",
     "위치를 고르면 촬영이 제한되나요?",
     "아닙니다. 고른 위치는 점선 틀과 안내 글, 그리고 기록에 남는 메모에만 쓰이고 녹화 시작은 위치를 읽지 않습니다(tests/capturespot.test.ts 의 '아무것도 잠그지 않는다').", ["reason"]),
    ("reason", "분석이 실패하면 이유와 다음 행동을 말한다 (QA 6번, 올린 뒤)",
     ["view-failed", "too-long", "fail-text", "failed-id", "test-fail"],
     "서버(요청 서비스)는 실패한 분석에 코드와 '다시 시도 가능 여부'만 주고, 처리 중 실패는 모두 recipe_process_uncertain, 시작 전 실패는 recipe_preflight_failed 로만 적습니다('요리 영상이 아님'만 따로 코드가 있고 구체적인 이유는 앱에 오지 않습니다). 그래서 이유는 전화기가 아는 것으로 만듭니다. "
     "failureText 는 (1) 뜻이 분명한 코드(보관 기간 지남·손상·읽지 못함·한도 초과)는 그대로 말하고, (2) 영상 길이가 서버가 확인한 최대 길이(/v1/capabilities 의 recipe_steps_verified_max_duration_s)보다 길면 '영상이 너무 길어요 — 자동 단계 나누기는 N분 이하만 받아요(이 영상 M분)'로 최대 길이를 말하고, "
     "(3) 그 밖에는 '자세한 이유는 서버가 알려 주지 않았어요'라고 사실대로 말한 뒤 다시 시도 방법을 줍니다(서버가 허락하면 '분석 다시 시도' 버튼, 아니면 홈에서 영상을 다시 올리기). "
     "팀이 처리 시간을 잰 8분을 넘는 영상에는 '처리 시간이 길어 실패할 수 있어요'를 가능성으로만 덧붙입니다. viewStatus 가 이 글을 stage 에 '제목. 본문' 모양으로 넣고, 화면은 stoppedLines 로 제목과 본문을 나눠 그립니다. "
     "최대 길이는 실패한 요청 하나당 한 번만 서버에 묻습니다(failedId).",
     "실패한 상태(코드·재시도 허용 여부), 영상 길이, 서버가 확인한 최대 길이", "제목 한 줄과 이유·다음 행동을 담은 본문",
     "QA: 약 8분 영상이 '분석에 실패했어요'만 보여 주었습니다. 왜 실패했는지는 이 변경으로 알 수 없고(서버가 이유를 주지 않음) 이 변경은 알려진 이유를 말하고 모르면 모른다고 말하는 것까지입니다.",
     "서버가 알려 주지 않은 이유를 앱이 짐작해서 보여 주나요?",
     "아닙니다. 길이는 앱이 가진 숫자(영상 길이)와 서버가 알려 준 숫자(최대 길이)를 견준 것이라 사실이고, 그 밖의 원인은 '알려 주지 않았어요'입니다. 8분 초과 안내는 '실패할 수 있어요'라는 가능성 표현으로만 씁니다.", ["before"]),
    ("before", "올리기 전에도 같은 길이를 확인한다 (QA 6번, 올리기 전)",
     ["caps-fn", "avail-fn", "send-check", "web-send", "test-long"],
     "분석 화면이 영상을 보내려 하면 sendWholeOriginal 이 영상을 복사하고 서버에 기록을 만들기 전에 recipeStepsAvailable 을 먼저 부릅니다. 이 함수는 /v1/capabilities 로 자동 분석이 켜져 있는지와 서버가 확인한 최대 길이를 읽습니다(recipeStepsCaps). "
     "예전에는 영상이 최대 길이보다 길면 false 를 돌려 화면이 '자동 단계 나누기가 꺼져 있어요'라고 했습니다. 이제 켜져 있는데 영상이 더 길면 limitError 를 던져 분석 화면의 실패 화면('영상이 너무 길어요 — N분 이하예요, 이 영상은 M분')이 보이고 '다른 영상 고르기'만 눌립니다. "
     "꺼져 있거나 물을 수 없을 때는 예전처럼 false 입니다. 웹 보내기 화면은 같은 오류를 '이어서 보내기' 없이 이유와 '처음으로'만 있는 화면으로 보냅니다.",
     "영상 길이, 서버의 capabilities", "true(계속), false(꺼짐·모름), 또는 길이 오류",
     "길이 확인은 이미 sendRecipeAnalysis 안에도 있었지만 그 앞의 확인이 길이를 '꺼짐'으로 말해 사용자가 이유를 몰랐습니다. 같은 확인을 복사·기록 전에 하고, 말도 같게 했습니다.",
     "서버가 응답하지 않으면 길이 오류가 되나요?",
     "아닙니다. 응답이 없거나 로그인이 없으면 recipeStepsCaps 가 null 이라 false(꺼짐·모름)이고, 길이 오류는 서버가 켜져 있고 최대 길이를 알려 준 경우에만 던집니다.", []),
]

EDGES = [
    ("keep", "restore", "data_flow", ["keep-fn", "take-kept"], "저장된 글이 시작할 때 takeKept 를 거쳐 저장소로 돌아온다"),
    ("restore", "bar", "reading_order", ["restore-fn", "card-bar"], "되살린 작업도 같은 저장소를 통해 홈 카드가 그린다"),
    ("poll", "reason", "data_flow", ["failed-id", "view-failed"], "상태 화면이 읽은 상태와 영상 길이·최대 길이가 viewStatus 로 들어가 이유가 된다"),
    ("reason", "before", "reading_order", ["fail-text", "avail-fn"], "올린 뒤의 이유와 올리기 전의 확인이 같은 길이 문구를 쓴다"),
]


def span(lines, start, count):
    """start(1부터)에서 시작하는 조각의 줄 수. count 가 None 이면 표지 줄의 중괄호가 닫힐 때까지"""
    if count is not None:
        return count
    depth, seen = 0, False
    for i in range(start - 1, len(lines)):
        for ch in lines[i]:
            if ch == "{":
                depth += 1
                seen = True
            elif ch == "}":
                depth -= 1
        if seen and depth <= 0:
            return i - start + 2
    raise SystemExit(f"중괄호가 닫히지 않았다: {lines[start - 1]}")


def main():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True).strip())
    sources = {}
    for sid, (path, marker, count) in SOURCES.items():
        raw = subprocess.check_output(["git", "show", f"{head}:{path}"], cwd=ROOT)
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start,
                        "end_line": min(start + span(lines, start, count) - 1, len(lines)), "commit": head}
    steps = []
    for idx, (sid, title, source_ids, explanation, input_, output, reason, question, answer, nxt) in enumerate(STEPS):
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": source_ids, "explanation": explanation, "input": input_, "output": output,
                      "reason": reason, "question": question, "answer": answer, "next": nxt})
    edges = [{"from": a, "to": b, "kind": kind, "source_ids": ids, "explanation": text} for a, b, kind, ids, text in EDGES]
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {
        "schema_version": "1.0", "id": KEY, "title": "팀원 QA: 숏폼 작업이 앱 종료 뒤에도 남고, 촬영 화면 문구가 바로잡히고, 분석 실패가 이유를 말하는 길",
        "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
        "issues": [{"key": KEY, "url": f"https://ssafy.atlassian.net/browse/{KEY}", "relation": "implements"},
                   {"key": "S15P31E109-885", "url": "https://ssafy.atlassian.net/browse/S15P31E109-885", "relation": "relates"},
                   {"key": "S15P31E109-881", "url": "https://ssafy.atlassian.net/browse/S15P31E109-881", "relation": "relates"},
                   {"key": "S15P31E109-882", "url": "https://ssafy.atlassian.net/browse/S15P31E109-882", "relation": "relates"}],
        "snapshot": {"head": head, "dirty": dirty, "digest": digest, "mode": "commit-blob-hashes"},
        "sources": sources, "steps": steps, "edges": edges,
        "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
        "limitations": [
            "휴대폰(Android·iOS)과 브라우저에서 화면을 직접 보지 못했습니다. 진행 막대·촬영 준비 문구·분석 상태 화면은 코드와 소스 글자 시험(npm test)으로만 확인했고, 레이아웃(막대 너비·두 줄 안내가 작은 화면에서 어떻게 보이는지)은 실기기에서 봐야 합니다.",
            "숏폼은 서버가 요청 하나의 응답으로 결과를 주므로, 앱이 닫힌 사이 서버가 끝낸 숏폼을 앱이 다시 찾을 방법이 없습니다. 만들던 숏폼은 '멈췄어요, 다시 만들기'로 돌아오며, 이어 가려면 서버에 작업 번호와 상태 조회가 필요합니다(이 변경에는 없음).",
            "'상태 새로고침' 버튼은 숏폼 카드가 아니라 영상 분석 상태 화면에 있었습니다. 숏폼 카드에는 제거할 버튼이 없었고, 분석 상태 화면의 버튼을 지웠습니다. 팀원이 말한 화면이 맞는지는 확인이 필요합니다.",
            "8분 영상이 실제로 왜 실패했는지는 확인하지 못했습니다(서버 로그를 보지 않았고, 요청 서비스가 이유를 앱에 주지 않습니다). 이 변경은 알려진 이유(길이·코드)를 말하고 모르면 모른다고 말합니다. 8분 초과 안내는 가능성 표현입니다.",
            "tsc 는 변경 전부터 있던 두 오류(react-native-keyboard-controller·expo-audio 모듈을 공유 node_modules 에서 찾지 못함)만 나오고 이 변경에서 늘지 않았습니다. 서버·배포·APK 는 건드리지 않았습니다.",
            "소스 파일이 바뀌면 고정 커밋의 원본을 읽습니다. 읽음 표시는 승인이나 완료를 뜻하지 않습니다.",
        ],
    }
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest, head, "dirty" if dirty else "clean")


if __name__ == "__main__":
    main()
