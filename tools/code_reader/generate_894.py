"""S15P31E109-894(뒤로 표시를 한 모양으로 맞추고 동의 화면을 K스타일로 다듬기)의 고정 코드 읽기 자료를 생성한다.

사용: 코드 변경을 커밋한 뒤 tools/code_reader 에서 `python generate_894.py`. 각 조각은 그 커밋(HEAD)의 파일 전체 바이트 SHA-256 과 줄 범위로 고정된다.
"""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-894"
APP = "apps/cooking_app/src/"

# 조각: id -> (경로, 시작 줄을 찾을 문구, 줄 수)
SOURCES = {
    "backbar": (APP + "components/ui.tsx", "export function BackBar(", 12),
    "settings": (APP + "app/(tabs)/settings.tsx", "S15P31E109-894 (K스타일 점검): the same", 2),
    "points": (APP + "app/points.tsx", "S15P31E109-894 (K스타일 점검): every pushed screen", 2),
    "account": (APP + "app/account.tsx", "S15P31E109-894: the shared", 2),
    "admin": (APP + "app/admin.tsx", "S15P31E109-894: the shared", 2),
    "consent-top": (APP + "app/usage-consent.tsx", "S15P31E109-894 (K스타일 점검): a screen starts", 4),
    "consent-radio": (APP + "app/usage-consent.tsx", "accessibilityRole=\"radio\"", 1),
    "consent-bottom": (APP + "app/usage-consent.tsx", "{busy ? <ActivityIndicator", 7),
    "test": ("apps/cooking_app/tests/paperTestPolicy.test.ts", "'../components/ui':`export const Button='Button',Chef='Chef',Icon='Icon'`", 1),
}

STEPS = [
    ("backbar", "모든 밀려 들어온 화면이 쓰는 공용 뒤로 막대", ["backbar"],
     "BackBar는 '← 화면 이름' 한 줄입니다. 화살표(arrow-back)와 화면 이름을 한 Pressable로 묶고, 누르면 받은 onBack을 그대로 부릅니다. 화면 읽기 프로그램에는 '뒤로 · 화면 이름'으로 읽힙니다. "
     "이 작업은 BackBar를 바꾸지 않았습니다. 이미 주간 랭킹·촬영 준비·레시피 카드 등이 쓰던 이 부품을, 따로 ‹ 막대를 그리던 네 화면도 쓰게 했을 뿐입니다.",
     "title(화면 이름), onBack(뒤로 갈 때 부를 함수)", "화면 맨 위 '← 화면 이름' 막대",
     "같은 역할의 부품이 화면마다 다른 모양(← 와 ‹, 18px 600과 17px 700)이면 사용자가 같은 동작인지 헷갈립니다(K스타일 체크리스트: 같은 부품의 모양 통일).",
     "BackBar는 어디로 돌아갈지 스스로 정하나요?",
     "아닙니다. 돌아갈 곳은 각 화면이 onBack으로 넘깁니다. 그래서 막대 모양만 바뀌고 이동 동작은 화면마다 이전과 같습니다.", ["swap"]),
    ("swap", "네 화면의 ‹ 막대를 BackBar로 바꾼다", ["settings", "points", "account", "admin"],
     "설정·내 포인트는 이전 Pressable의 onPress 식(router.canGoBack()이면 back, 아니면 /me로 replace)을 그대로 onBack에 넘깁니다. 받을 계좌·리워드 운영은 원래 쓰던 back 함수를 그대로 넘깁니다. "
     "설정은 '‹ 기록장' 아래에 큰 '설정' 제목이 따로 있었는데, 다른 화면처럼 막대 하나('← 설정')로 합쳤습니다. 쓰이지 않게 된 Icon·Pressable 가져오기는 지웠습니다.",
     "각 화면이 쓰던 뒤로 함수", "같은 함수를 부르는 BackBar",
     "모양만 맞추고 이동 동작은 건드리지 않아, 다른 작업(887·889)이 같은 파일에서 고친 줄과도 겹치지 않습니다.",
     "설정에서 뒤로 가면 여전히 기록장으로 가나요?",
     "네. onBack이 이전과 같은 식이라 기록장의 톱니에서 왔으면 back, 바로 열었으면 /me로 갑니다. 막대 글자만 '기록장'에서 지금 화면 이름 '설정'으로 바뀌었습니다.", ["consent"]),
    ("consent", "동의 화면의 제목·선택 칸·버튼 정리", ["consent-top", "consent-radio", "consent-bottom"],
     "제목을 s.h2에서 화면 제목 크기 s.title로 키우고 header 역할을 붙였습니다. 안내를 불러오지 못했을 때(policy 없음·busy 아님·message 있음)만 걱정 캐릭터를 보입니다. "
     "선택 칸은 '● '/'○ ' 글자 대신 radio-button-on/off 아이콘을 쓰고, 고른 칸은 옅은 주황 바탕으로 칠합니다. accessibilityRole=radio·aria-checked·disabled 조건과 onPress(setChoices)는 그대로입니다. "
     "아래 버튼은 주 버튼(다시 확인/저장) + '나중에 선택하기' 테두리 버튼 둘만 두고, 다른 화면으로 가는 '학습 활용 동의는 설정에서 확인'은 링크 글자로 바꿨습니다. 링크도 이전처럼 /settings로 replace 합니다.",
     "policy·choices·busy·pending·message 상태", "같은 상태를 보여 주는 정리된 화면",
     "작은 제목 시작, 글자 기호, 테두리 버튼 남발은 K스타일의 '하지 말 것' 목록에 있습니다.",
     "저장 순서나 보내는 내용이 바뀌었나요?",
     "아닙니다. load·save 함수와 보내는 본문(consentEventBody)은 바뀌지 않았습니다. 바뀐 것은 JSX의 모양뿐입니다.", ["test"]),
    ("test", "시험의 가짜 부품에 새로 쓴 이름을 더한다", ["test"],
     "paperTestPolicy 시험은 동의 화면을 esbuild로 묶을 때 components/ui와 lib/theme을 가짜 모듈로 바꿉니다. 화면이 Chef·Icon·FONT를 새로 가져오므로 가짜 모듈에도 그 이름을 더했습니다. "
     "시험이 확인하는 내용(모집 평가 모드에서 화면이 서버를 부르지 않는다)은 그대로입니다.",
     "가짜 모듈 정의", "묶기가 성공하는 시험", "가져오는 이름이 가짜 모듈에 없으면 esbuild가 'No matching export'로 멈춥니다.",
     "시험의 기대값을 바꿨나요?", "아닙니다. 가짜 모듈이 내보내는 이름만 늘렸습니다.", []),
]

EDGES = [
    ("swap", "backbar", "calls", ["settings", "backbar"], "네 화면이 BackBar에 title과 기존 뒤로 함수를 넘긴다"),
    ("consent", "test", "data_flow", ["consent-top", "test"], "동의 화면이 새로 가져오는 이름을 시험의 가짜 모듈도 내보낸다"),
]


def main():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    sources = {}
    for sid, (path, marker, count) in SOURCES.items():
        raw = subprocess.check_output(["git", "show", f"{head}:{path}"], cwd=ROOT)
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start, "end_line": min(start + count - 1, len(lines)), "commit": head}
    steps = []
    for idx, (sid, title, source_ids, explanation, input_, output, reason, question, answer, nxt) in enumerate(STEPS):
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": source_ids, "explanation": explanation, "input": input_, "output": output,
                      "reason": reason, "question": question, "answer": answer, "next": nxt})
    edges = [{"from": a, "to": b, "kind": kind, "source_ids": ids, "explanation": text} for a, b, kind, ids, text in EDGES]
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {
        "schema_version": "1.0", "id": KEY, "title": "뒤로 표시를 공용 BackBar로 맞추고 동의 화면 모양을 K스타일로 다듬은 길",
        "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
        "issues": [{"key": KEY, "url": f"https://ssafy.atlassian.net/browse/{KEY}", "relation": "implements"}],
        "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "commit-blob-hashes"},
        "sources": sources, "steps": steps, "edges": edges,
        "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
        "limitations": [
            "웹 내보내기를 375x812로 띄워 로그인 없이 설정·내 포인트·받을 계좌·동의 화면만 확인했습니다. 실기기 Android와 로그인한 상태의 동의 선택 칸은 보지 못했습니다.",
            "npm test 749건과 tsc 타입 검사를 통과했습니다. 화면 이동을 자동으로 누르는 시험은 이 변경에 따로 더하지 않았습니다.",
            "소스 파일이 바뀌면 고정 커밋의 원본을 읽습니다. 읽음 표시는 승인이나 완료를 뜻하지 않습니다.",
        ],
    }
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest, head)


if __name__ == "__main__":
    main()
