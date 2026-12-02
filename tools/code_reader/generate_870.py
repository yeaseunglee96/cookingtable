"""S15P31E109-870(인스타 카드뉴스를 숏폼 8가지 디자인으로 서버에서 그리기)의 고정 코드 읽기 자료를 생성한다.

사용: 코드 변경을 커밋한 뒤 tools/code_reader 에서 `python generate_870.py`. 각 조각은 그 커밋(HEAD)의 파일 전체 바이트 SHA-256 과 줄 범위로 고정된다
(줄 범위는 표지 문구를 찾아 정하므로 코드가 조금 움직여도 다시 만들면 맞는다).
"""
import hashlib
import json
import subprocess

from server import ROOT, HERE, validate_lesson

KEY = "S15P31E109-870"
JAVA = "services/app-service/src/main/java/com/robotable/app/"
APP = "apps/cooking_app/src/"

# 조각: id -> (경로, 시작 줄을 찾을 문구, 줄 수)
SOURCES = {
    "tab": (APP + "components/SnsCards.tsx", "// S15P31E109-870: the server's cards.", 22),
    "share": (APP + "lib/servercards.ts", "export function serverCardsFor(", 4),
    "plan": (APP + "lib/servercardscore.ts", "export function cardFormPlan(", 34),
    "entry": (JAVA + "CardNews.java", "Map<String, Object> render(@Caller.Owner String owner", 50),
    "group": (JAVA + "CardNews.java", "static List<Group> group(", 19),
    "draw": (JAVA + "CardNews.java", "if (!RENDERS.tryAcquire(30, TimeUnit.SECONDS))", 30),
    "keep": (JAVA + "CardNews.java", "private Map<String, Object> keep(UUID user", 9),
    "stale": (JAVA + "CardNews.java", "private void dropStale(UUID user)", 8),
    "make": (JAVA + "CardLooks.java", "private BufferedImage make(Look look, Kind k, Ctx x", 20),
    "timeline": (JAVA + "CardLooks.java", "private void timeline(ShortCanvas c, Kind k, Ctx x)", 27),
    "canvas": (JAVA + "ShortCanvas.java", "ShortCanvas(ShortFonts fonts, List<Rectangle2D> ink, int w", 14),
    "carousel": (JAVA + "InstagramPublish.java", "Map<String, Object> carousel(@Caller.Owner String owner", 40),
    "cardurls": (JAVA + "InstagramPublish.java", "List<String> cardUrls(UUID user, List<String> ids)", 10),
    "apppost": (APP + "components/InstagramPublish.tsx", "async function postCards(first: ServerCards)", 9),
    "postform": (APP + "lib/servercards.ts", "export async function postServerCards(", 5),
}

# 단계: id, 제목, 조각들, 설명, 입력, 출력, 변경 이유, 이해 질문, 해설, 다음 단계
STEPS = [
    ("tab", "앱 SNS 카드 탭이 서버에 카드를 요청한다", ["tab", "share"],
     "공유 화면의 SNS 카드 탭(SnsCards)은 화면이 열릴 때와 스타일(tone)·기록 내용이 바뀔 때마다 이 효과(useEffect)를 돌립니다. 팀 서비스에 로그인해 있으면(serverCardsUsable) "
     "폰에서 아무것도 그리지 않고 serverCardsFor(rec, tone)로 서버에 카드를 요청한 뒤 서버가 준 JPEG 주소를 Image로 미리 봅니다. serverCardsFor는 같은 기록·같은 스타일이면 한 번만 요청하고 "
     "진행 중인 요청도 나눠 씁니다(createCardCache). 그래서 아래에서 인스타그램 올리기 단추가 부르는 같은 함수가 이 미리보기와 똑같은 카드를 얻습니다. 서버에 닿지 못하면(오류·시간 초과 60초·로그인 없음) "
     "옛 방식(폰이 Pretendard로 직접 그리기)으로 돌아갑니다.",
     "rec(기록: 요리 이름·단계·사진), tone(고른 숏폼 스타일)", "서버 카드 목록(미리보기 주소·media_id), 또는 옛 카드로의 되돌아감",
     "리틱체는 글꼴 파일을 서버 밖으로 낼 수 없어서(라이선스) 숏폼과 같은 디자인은 서버만 그릴 수 있습니다. 앱은 서버가 그린 그림만 받습니다.",
     "서버가 대답하지 않으면 사용자는 카드를 못 보나요?",
     "아닙니다. 실패하면 mode가 local로 바뀌고 예전 카드(휴대폰 View·웹 캔버스)가 그려지며 '서버에 닿지 못해 간단한 카드로 만들었어요'가 보입니다.", ["plan"]),
    ("plan", "요청에 무엇을 싣나", ["plan"],
     "cardFormPlan은 서버 계약(POST /publish/cards)대로 글 칸(dish·minutes·mark·style·hook·cta·level·serv·date)과 단계마다 label·at, 사진 파일(photo_0…photo_N, 단계 번호가 이름에 들어감), "
     "그리고 표지 사진(cover)을 정합니다. 서버에 있는 사진만 보내고(here), 사진이 없는 단계는 번호만 비워 둡니다. 마지막 단계 사진이 곧 표지 사진이면 cover를 따로 보내지 않습니다. "
     "이름이 거의 같은 이웃 단계는 하나로 합치고(mergeSimilar, 숏폼과 같은 규칙) 30단계를 넘으면 고르게 30개만 보냅니다.",
     "rec, tone, 사진이 이 폰에 있는지 알려 주는 함수", "FormPlan(글 칸 목록, 파일 목록)",
     "무엇을 보낼지를 순수 함수로 떼어 두면 FormData·네트워크 없이 단위 시험(tests/style.test.ts)이 됩니다.",
     "사진이 일부 없는 기록은 어떻게 되나요?",
     "그 단계의 photo_i만 빠지고 label·at은 그대로 가서 서버가 그 단계 카드를 어두운 바탕에 글만으로 그립니다.", ["entry"]),
    ("entry", "서버가 요청을 먼저 검사한다", ["entry"],
     "CardNews.render는 카드를 그리기 전에 입력을 끝까지 검사합니다: 요리 이름 1~40자, 소개·마무리 40자, 단계 1~30개, 존재하지 않는 단계의 사진, 한 장 5MB·전체 60MB, 실제 JPEG/PNG인지(파일의 첫 바이트로 확인), "
     "화소 수 상한(1,600만). 서버 힙이 512MiB라 사진은 파일 스트림으로 확인하고 카드를 그릴 때 한 장씩만 읽어 들입니다. 단계 이름은 request.getParameterValues로 읽습니다: List<String> 매개변수로 받으면 쉼표가 든 한 단계 이름('양파, 고추 볶기')이 두 단계로 갈라지기 때문입니다. "
     "검사를 모두 통과한 뒤에야 로그인한 사용자(app.userId)를 확인하고 그리기 칸(세마포어 2개)을 얻습니다.",
     "multipart 요청(글 칸·단계 이름·사진 파일)", "검증을 통과한 단계 이름·사진 바이트, 또는 415·413·422·401",
     "잘못된 요청이 그리기 칸과 메모리를 쓰지 않게 하고, 실패한 요청이 DB에 아무것도 남기지 않게 합니다.",
     "사진 크기를 왜 파일을 읽기 전에 합쳐 보나요?",
     "여러 장이 합쳐 60MB를 넘는 요청을 파일 바이트를 모두 읽기 전에 413으로 거절해 메모리를 아끼려는 것입니다.", ["group"]),
    ("group", "단계가 많으면 카드 8장으로 묶는다", ["group"],
     "인스타그램 캐러셀은 10장까지라 표지와 마무리를 빼면 단계 카드는 8장(MAX_STEP_CARDS)입니다. group은 단계가 8개를 넘으면 이웃한 두 단계를 합친 이름이 가장 짧은 쪽부터(같으면 앞쪽) 하나로 합칩니다. "
     "짧은 이름끼리 합치면 두 줄 안에 읽히고 긴 이름은 그대로 두기 때문입니다. 합친 이름은 ' · '로 잇고 응답의 from에 원래 단계 번호가 남습니다. 순서는 바뀌지 않고 모든 단계가 정확히 한 카드에 들어갑니다.",
     "단계 이름 목록, 최대 카드 수", "카드 계획(Group: 합친 원래 단계들 + 카드에 쓸 이름)",
     "건너뛰면 내용이 사라지고 합치면 모든 단계가 보입니다. 규칙이 정해져 있어 같은 입력은 늘 같은 카드가 나옵니다.",
     "단계가 12개면 카드는 몇 장인가요?",
     "표지 1 + 단계 8 + 마무리 1 = 10장입니다. 단계 카드의 번호는 카드 기준(01~08)이고 응답의 steps=12, shown=8, merged=true로 앱이 알 수 있습니다.", ["draw"]),
    ("draw", "카드를 그리고 JPEG로 보관한다", ["draw", "keep", "stale"],
     "표지(finished 사진) → 단계 카드마다(합친 카드는 그 안에서 사진이 있는 마지막 단계의 사진) → 마무리 순서로 CardLooks에 그리게 합니다. 한 장이 그려질 때마다 keep이 JPEG로 구워(인스타그램 API는 JPEG만 받음) "
     "publish_media에 넣고 id(ca4d5e10으로 시작하는 32자 16진수)와 공개 주소를 돌려줍니다. 중간에 실패하면 finally에서 이번 요청이 넣은 카드만 지웁니다(PublishMediaCleanup.drop). "
     "성공하면 같은 사람의 한 시간 지난 카드를 지우고(dropStale), 밤마다 하루 지난 카드를 지웁니다(sweep) — 스타일을 여러 번 바꿔도 DB가 불어나지 않게 하려는 것입니다.",
     "검증된 사진 바이트·카드 계획·스타일·mark", "cards[](kind·step·from·media_id·url·bytes), media_ids",
     "카드는 한 번 그려 공개 주소로 두면 앱이 미리 보고 인스타그램이 그 주소에서 직접 가져가므로 사진을 다시 올릴 필요가 없습니다.",
     "다른 사람의 카드가 지워질 수 있나요?",
     "지우는 SQL은 user_id와 카드 id 머리(ID_MARK)로만 고르고, 블로그 사진처럼 머리가 없는 id는 건드리지 않습니다(CardNewsTest).", ["looks"]),
    ("looks", "8가지 디자인을 4:5 크기로 그린다", ["make", "timeline", "canvas"],
     "CardLooks.make는 사진을 카드 전체에 덮어 그리고(폴라로이드만 종이 위 정사각형 칸) 스타일 키에 따라 retro·magazine·neon·counter·sticker·polaroid·timeline·wide 중 하나가 장식과 글을 얹습니다. "
     "색·글꼴(제목·단계 번호·완성!은 리틱체)·글자 맞춤·빛번짐·스티커는 숏폼의 ShortLooks와 ShortCanvas를 그대로 씁니다. 숏폼은 9:16(720x1280)이라 카드(720x900)는 380이 짧습니다: "
     "위쪽 글은 그 자리, 가운데 글은 190, 아래쪽 글은 380 가까이 올려 가장자리와의 거리가 같습니다(mid·bot). 예로 timeline은 진행 점(점 수 = 카드 단계 수, 단계 i는 i개 채움)을 아래쪽에 그립니다. "
     "ShortCanvas에는 크기·배율 인자만 더했고(720x900을 1.5배 = 1080x1350, 글자는 윤곽선이라 또렷함) 인자를 안 주면 숏폼의 720x1280 그대로입니다.",
     "사진, 스타일, 카드 종류(표지·단계·마무리), 이름·단계 수·분·소개·덧붙임", "1080x1350 RGB 그림",
     "카드마다 새 디자인을 만들지 않고 숏폼과 같은 시안을 4:5로 옮겨, 숏폼과 카드뉴스가 같은 모양으로 나옵니다.",
     "숏폼 영상 카드가 바뀌지는 않았나요?",
     "크기를 주지 않는 기존 경로의 그림은 바뀌지 않았습니다: 8가지 × 1·3·8·20단계 카드의 화소 해시가 변경 전과 같았고, ShortCanvasSizeTest가 새 인자의 뜻을 지킵니다.", ["post"]),
    ("post", "인스타그램에는 카드 id로 올린다", ["carousel", "cardurls"],
     "POST /publish/instagram/carousel은 image 파일 대신 media_id를 여러 번 받을 수 있게 되었습니다(릴스·스토리가 이미 media_id를 쓰는 것과 같습니다). 사진과 카드 id를 함께 보내면 422, 둘 다 없으면 422입니다. "
     "cardUrls는 id마다 이 사람의 JPEG 카드인지 확인하고(남의 것·없는 것·영상은 404) 공개 주소로 바꿉니다. 이 카드들은 이번 요청이 만든 것이 아니라서 게시가 실패해도 지우지 않습니다(keep 목록에 넣지 않음): 같은 카드로 다시 시도할 수 있습니다. "
     "기존 image 경로는 그대로입니다(PublishCleanupTest).",
     "caption, record_id, media_id 여러 개(순서대로)", "인스타그램 게시물 주소(url)",
     "카드를 다시 올리지 않으므로 느린 폰 회선에서도 올리기가 빠르고, 인스타그램이 가져가는 그림은 미리 본 그림과 정확히 같습니다.",
     "다른 사람의 카드 id를 보내면 어떻게 되나요?",
     "cardUrls가 user_id와 content_type을 함께 조회해 404 'no such card'로 거절하고 인스타그램에는 아무것도 보내지 않습니다(CardNewsTest).", ["apppost"]),
    ("apppost", "앱이 카드 id를 보내고, 카드가 없으면 한 번 다시 그린다", ["apppost", "postform"],
     "인스타그램에 올리기 단추(InstagramPublish)는 카드 탭이 이미 요청한 같은 그림(serverCardsFor)을 기다렸다가 postServerCards로 media_id를 순서대로 보냅니다. 서버가 404를 주면(같은 사람이 한 시간 뒤 다시 그려 오래된 카드가 지워진 경우) "
     "캐시를 비우고(dropServerCards) 카드를 다시 그린 뒤 한 번만 다시 올립니다. 서버 카드를 끝내 못 만들면 예전처럼 단계 사진을 올리고 확인 창에 '카드를 만들지 못해 단계 사진을 그대로 올려요'라고 알립니다.",
     "서버 카드(media_id 목록), caption", "게시물 주소, 또는 안내 문구",
     "미리 본 카드와 올라가는 카드가 같아야 하고, 서버 사정으로 올리기가 막히지는 않아야 합니다.",
     "미리보기에서 한 시간이 지나 올리면 어떻게 되나요?",
     "앱의 캐시는 15분이면 다시 그리고, 그 전에 서버가 카드를 지웠어도 404 한 번에 다시 그려 올립니다.", []),
]

EDGES = [
    ("tab", "plan", "calls", ["tab", "plan"], "serverCardsFor가 renderServerCards를 거쳐 cardFormPlan을 부른다"),
    ("plan", "entry", "http", ["plan", "entry"], "앱이 POST /api/app/v1/publish/cards 로 만든 multipart 요청을 보낸다"),
    ("entry", "group", "calls", ["entry", "group"], "검증을 통과한 단계 이름을 group 으로 8장 이내로 묶는다"),
    ("group", "draw", "data_flow", ["group", "draw"], "카드 계획(합친 단계와 이름)이 그리기 순서의 입력이 된다"),
    ("draw", "looks", "calls", ["draw", "make"], "looks.cover·step·end 가 CardLooks.make 로 카드 한 장을 그린다"),
    ("looks", "post", "data_flow", ["keep", "carousel"], "keep 이 publish_media 에 둔 카드의 id 를 carousel 이 media_id 로 받아 공개 주소로 올린다"),
    ("apppost", "post", "http", ["apppost", "carousel"], "앱이 POST /publish/instagram/carousel 에 media_id 를 순서대로 보낸다"),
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
        "schema_version": "1.0", "id": KEY, "title": "인스타 카드뉴스를 숏폼 8가지 디자인으로 서버에서 그리고, 그 카드 그대로 인스타그램에 올리는 경로",
        "jira_url": f"https://ssafy.atlassian.net/browse/{KEY}",
        "issues": [{"key": KEY, "url": f"https://ssafy.atlassian.net/browse/{KEY}", "relation": "implements"},
                   {"key": "S15P31E109-747", "url": "https://ssafy.atlassian.net/browse/S15P31E109-747", "relation": "relates"}],
        "snapshot": {"head": head, "dirty": False, "digest": digest, "mode": "commit-blob-hashes"},
        "sources": sources, "steps": steps, "edges": edges,
        "action": {"type": "code_reading.open", "method": "GET", "href": f"/read/{KEY}", "walkthrough_id": KEY, "snapshot_digest": digest},
        "limitations": [
            "서버 쪽은 Java 단위·HTTP 시험(CardLooksTest·CardNewsTest·ShortCanvasSizeTest)과 8가지 디자인 견본 PNG를 눈으로 비교한 것까지 확인했습니다. 실제 인스타그램 게시와 실기기·웹 화면은 확인하지 않았습니다.",
            "이 자료는 코드 경로를 정적으로 읽은 설명입니다. 앱 쪽(SnsCards·InstagramPublish)은 타입 검사와 순수 함수 시험으로만 확인했고 화면을 실행해 보지 않았습니다.",
            "사진의 EXIF 회전은 읽지 않습니다(ImageIO가 무시하므로 기존 숏폼 스토리 카드와 같습니다).",
            "소스 파일이 바뀌면 고정 커밋의 원본을 읽습니다. 읽음 표시는 승인이나 완료를 뜻하지 않습니다.",
        ],
    }
    validate_lesson(lesson)
    out = HERE / "lessons" / f"{KEY}.json"
    out.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out, digest, head)


if __name__ == "__main__":
    main()
