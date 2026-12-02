"""S15P31E109-863의 고정 코드 읽기 자료를 생성한다 (B안 기기별 안내)."""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-863"
PARTS = [
    ("layout", "웹에서만 띠를 화면 위에 얹기", "apps/cooking_app/src/app/_layout.tsx", "const stack = (",
     "앱의 맨 바깥 화면 묶음(Stack)을 변수로 만든 뒤, 웹이면 그 위에 DeviceGuide를 놓고 아래에 화면을 둔다. 설치형 앱(Android·iOS)은 예전과 똑같이 Stack만 그린다.",
     "Platform.OS", "웹: [안내 띠, 화면] 세로 배치 / 앱: 화면만", "설치형 앱의 화면 구조를 한 줄도 바꾸지 않으려고 웹 분기에서만 감싼다."),
    ("kind", "기기 판별", "apps/cooking_app/src/lib/deviceGuide.ts", "export function guideKind(env: GuideEnv): GuideKind {",
     "아이폰·아이패드(데스크톱 모드 포함)면 띠 없음, User-Agent에 Android가 있으면 앱 설치 안내, 창 폭 840px 이상이면서 마우스 같은 정밀 포인터·hover가 있고 터치가 0이면 PC 안내로 정한다.",
     "userAgent, maxTouchPoints, (pointer: fine), (hover: hover), 창 폭", "\"pc\" | \"android\" | null", "User-Agent만으로 PC를 정하면 데스크톱 모드 휴대폰이 PC로 잡히므로 포인터·터치를 함께 본다."),
    ("closed", "닫은 기기 기억", "apps/cooking_app/src/lib/deviceGuide.ts", "export function wasClosed(store: Store, kind: \"pc\" | \"android\"): boolean {",
     "localStorage에 종류별 키를 \"1\"로 남기고 읽는다. 저장소가 막힌 브라우저에서는 예외를 삼키고 다음 방문에 다시 보인다.",
     "localStorage", "true/false", "개인 정보 보호 모드에서 앱이 멈추지 않게 한다."),
    ("view", "띠 그리기", "apps/cooking_app/src/components/DeviceGuide.tsx", "export function DeviceGuide() {",
     "판별 결과와 닫음 기록을 보고 PC 띠, Android 띠, 아무것도 안 그림 중 하나를 고른다. 닫기 버튼은 화면 읽기 이름 \"휴대폰 안내 닫기\"를 가진다.",
     "guideKind, wasClosed", "PcGuide 또는 AndroidGuide", "닫으면 상태와 저장소를 함께 바꿔 바로 사라지고 새로고침해도 다시 안 뜬다."),
    ("pc", "PC 띠와 QR 코드", "apps/cooking_app/src/components/DeviceGuide.tsx", "function PcGuide({ onClose }: { onClose: () => void }) {",
     "지금 주소에서 쿼리·해시를 뺀 origin+pathname으로 QR 행렬을 만들고 SVG 경로 하나로 그린다. Android 앱 받기는 실제 <a href>라 같은 탭에서 내려받는다.",
     "location.origin, location.pathname", "QR SVG, 안내 문구, 앱 받기 링크", "로그인 링크의 일회용 토큰이 QR에 실리지 않게 쿼리를 뺀다. 외부 QR 서비스는 /app/ 보안 정책(CSP)에 막히므로 로컬에서 만든다."),
    ("qr", "QR 인코더", "apps/cooking_app/src/lib/qrcode.ts", "export function qrMatrix(text: string): boolean[][] | null {",
     "주소를 UTF-8 바이트로 바꿔 가장 작은 버전(1~10, 오류 정정 M)을 고르고, 데이터·Reed-Solomon 오류 정정 코드를 블록별로 섞어 지그재그로 놓은 뒤 벌점이 가장 낮은 마스크를 고른다.",
     "주소 문자열", "검은 칸 true / 흰 칸 false 행렬, 너무 길면 null", "새 패키지 없이 표준 절차대로 만든다. 독립 파이썬 구현과 코드워드가 같고 OpenCV로 읽히는 것을 확인했다."),
    ("participate", "모집 페이지 PC 버튼", "apps/participant-guide-preview/a-participation.js", "const desktop = !iPhone",
     "같은 기준(아이폰 아님, Android 아님, 터치 0, 정밀 포인터, hover)으로 PC를 가린다. PC면 접수 화면에 휴대폰으로 여는 QR 상자를 먼저 놓고, 넓은 버튼은 웹 보내기, APK는 아래 글자 링크로 둔다.",
     "navigator, matchMedia", "PC: QR + 웹 보내기 버튼 + APK 링크 / Android·아이폰: 이전과 같음", "PC에서 큰 버튼이 휴대폰용 APK 내려받기가 되던 문제를 고친다. qr.js는 qrcode.ts를 그대로 묶은 파일이다."),
    ("check", "배포 전 결과물 검사", "apps/cooking_app/tools/web-release-check.py", "def refs(root):",
     "index.html과 JS 번들이 가리키는 /app/_expo·/app/assets 파일이 결과물에 모두 있는지, LFS 포인터가 섞이지 않았는지 본다. compare는 운영 폴더와 비교해 추가·교체·남는 파일을 나눈다.",
     "web export 폴더, 운영 sha256 목록", "missing, lfs_pointers, added, replaced, hashed_name_bytes_changed", "S15P31E109-827에서 긴 경로 때문에 글꼴 29개가 빠졌던 사고를 배포 전에 잡는다."),
]


def main():
    sources, steps = {}, []
    for idx, (sid, title, path, marker, explanation, input_, output, reason) in enumerate(PARTS):
        raw = (ROOT / path).read_bytes()
        lines = raw.decode("utf-8").splitlines()
        start = next(i for i, line in enumerate(lines, 1) if marker in line)
        sources[sid] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "start_line": start, "end_line": min(start + 19, len(lines))}
        steps.append({"id": sid, "title": f"{idx + 1}. {title}", "source_ids": [sid], "explanation": explanation,
                      "input": input_, "output": output, "reason": reason,
                      "question": "이 단계에서 어떤 값이 다음 단계로 넘어가나요?", "answer": output,
                      "next": [PARTS[idx + 1][0]] if idx + 1 < len(PARTS) else []})
    edges = [{"from": PARTS[i][0], "to": PARTS[i + 1][0], "kind": "data_flow", "source_ids": [PARTS[i][0]],
              "explanation": f"{PARTS[i][1]}의 결과가 {PARTS[i + 1][1]}로 이어진다."} for i in range(len(PARTS) - 1)]
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    digest = hashlib.sha256(json.dumps({"sources": sources, "steps": steps, "edges": edges}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    lesson = {"schema_version": "1.0", "id": KEY, "title": "웹앱과 모집 페이지가 기기에 따라 휴대폰 안내를 다르게 보여 주는 경로",
              "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
              "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "worktree-file-hashes"},
              "sources": sources, "steps": steps, "edges": edges,
              "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
              "limitations": ["코드 경로, 단위 시험, 로컬·운영 Chrome 3기기 흉내(PC·Android·iPhone) 캡처로 확인한 설명이다. 실제 아이폰 사파리는 별도 실기기 QA다.",
                              "소스 파일이 바뀌면 고정 커밋의 원본을 읽는다. 읽음 표시는 승인이나 완료를 뜻하지 않는다."]}
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest)


if __name__ == "__main__":
    main()
