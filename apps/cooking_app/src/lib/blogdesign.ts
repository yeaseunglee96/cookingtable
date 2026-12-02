// 블로그 스타일 10가지 (S15P31E109-978, 사용자 결정 11/20: "블로그 시안이 숏폼 스타일 8개에 묶일 필요가 없다. 블로그 시안 10개를 새로운 블로그 스타일로 지정해라").
// 숏폼 스타일(stylecore.ts 의 TONES 8가지)과 따로 고르고 따로 저장하는 값이다. 글 문장은 domain.blog() 가 그대로 만들고(말투는 지금처럼 숏폼 스타일을 따른다),
// 여기서는 그 글(BlogDoc)에 모양만 입힌다: Blogger 로 올라가는 인라인 스타일 HTML(blogDesignHtml)과, 앱 미리보기가 같이 쓰는 색 표(PALETTE).
// 열 가지는 각각 참고한 공개 디자인 시스템(getdesign.md)의 자기 색·글자 크기·여백·모서리를 쓴다(로고·이름·그림·사진·전용 글꼴은 쓰지 않는다. 글 안에 브랜드 이름도 없다).
//   editorial 에디토리얼(WIRED 참고) · photocard 사진 카드(Airbnb) · photofirst 사진 우선(Pinterest) · calmdoc 차분한 문서(Notion) · gallery 여백 갤러리(Apple)
//   cafemenu 카페 메뉴판(Starbucks) · colorblock 색 블록(The Verge) · playlist 다크 플레이리스트(Spotify) · poster 큰 활자 포스터(Nike) · paper 종이 서재(Claude)
// Blogger 글에는 글꼴 파일·외부 CSS·스크립트를 넣을 수 없어 글꼴은 "오픈 글꼴, 그다음 기기 기본" 목록으로만 지정한다(실제로는 기기 글꼴로 보인다).
// 사진 자리표 <img src='#k' /> 는 그대로다: 서버(GooglePublish.withPhotos)가 k 번째 사진 주소로 바꾼다(같은 자리표를 두 번 써도 둘 다 바뀐다).
// 순수 코드(React·저장소 없음)라 단위 시험이 쉽다(tests/blogdesign.test.ts).
import type { BlogDoc } from "./domain";

export type BlogDesign = "editorial" | "photocard" | "photofirst" | "calmdoc" | "gallery" | "cafemenu" | "colorblock" | "playlist" | "poster" | "paper";

// 고르는 화면에 보이는 차례와 이름
export const BLOG_DESIGNS: [BlogDesign, string][] = [
  ["editorial", "에디토리얼"], ["photocard", "사진 카드"], ["photofirst", "사진 우선"], ["calmdoc", "차분한 문서"], ["gallery", "여백 갤러리"],
  ["cafemenu", "카페 메뉴판"], ["colorblock", "색 블록"], ["playlist", "다크 플레이리스트"], ["poster", "큰 활자 포스터"], ["paper", "종이 서재"],
];

// 이름 밑에 보이는 설명: 모양이 어떤지 한 줄
export const BLOG_DESIGN_INFO: Record<BlogDesign, string> = {
  editorial: "잡지 기사처럼: 가는 선, 명조 본문과 큰 명조 단계 제목, 작은 대문자 라벨, 모서리 없는 큰 사진",
  photocard: "사진이 위에 오는 둥근 카드: 사진 위 왼쪽의 알약 번호 배지, 부드러운 그림자 한 단계",
  photofirst: "맨 위 큰 사진, 모든 모서리 둥글게, 사진 위 알약 라벨(번호·이름), 그림자 없이 납작하게",
  calmdoc: "따뜻한 종이 위의 흰 카드: 작은 라벨과 색 점, 체크 칸 재료, 선 없이 여백으로 구분",
  gallery: "흰 면과 연회색 면을 번갈아 깐 큰 화면: 폭 가득 사진, 굵고 또렷한 제목, 넉넉한 여백, 짙은 면의 팁",
  cafemenu: "따뜻한 크림 바탕의 흰 카드와 짙은 초록 띠: 재료는 이름·양 표, 번호는 둥근 알약",
  colorblock: "검은 바탕에 굵은 색 블록: 큰 제목, 고정폭 대문자 라벨, 가는 세로선 타임라인",
  playlist: "어두운 바탕의 둥근 카드: 재료는 곡목 목록처럼, 단계는 앨범 카드와 초록 알약",
  poster: "직각 모서리와 폭 가득 사진, 사진 위 굵은 번호 블록, 칩과 얇은 선",
  paper: "따뜻한 종이색 바탕, 가볍게 쓴 명조 제목, 크림색 카드와 알약, 팁은 주황 블록",
};

/** 처음 쓰는 사람(저장된 값이 없을 때)이 보는 블로그 스타일: 사진이 글을 이끄는 사진 카드(둥근 카드·알약 배지·그림자 한 단계) */
export const DEFAULT_BLOG_DESIGN: BlogDesign = "photocard";

/** 저장소 키(style.ts 가 읽고 쓰고, 로그아웃 때도 지우지 않는 기기 설정이라 logoutwipe.ts 의 KEEP 에도 있다) */
export const BLOG_DESIGN_KEY = "recipick-blog-design";

const isDesign = (v: unknown): v is BlogDesign => typeof v === "string" && BLOG_DESIGNS.some(([k]) => k === v);

// 저장된 값 또는 넘어온 값을 지금의 블로그 스타일로. 모르는 값(옛 빌드·깨진 값)은 기본값.
export function blogDesignOf(v: unknown): BlogDesign {
  return isDesign(v) ? v : DEFAULT_BLOG_DESIGN;
}

// 저장된 글(JSON {"design": "..."})을 블로그 스타일로. changed = 읽을 수 없는 값이라 다시 써야 한다. 아무것도 없으면 기본값이고 changed 는 거짓.
export function migrateBlogDesign(raw: string | null | undefined): { design: BlogDesign; changed: boolean } {
  if (raw == null || raw === "") return { design: DEFAULT_BLOG_DESIGN, changed: false };
  try {
    const v = JSON.parse(raw);
    const d = v && typeof v === "object" && !Array.isArray(v) ? (v as { design?: unknown }).design : undefined;
    return isDesign(d) ? { design: d, changed: false } : { design: DEFAULT_BLOG_DESIGN, changed: true };
  } catch {
    return { design: DEFAULT_BLOG_DESIGN, changed: true };
  }
}
export const serializeBlogDesign = (design: BlogDesign) => JSON.stringify({ design });

// ---------- 색 표: 디자인마다 자기 시스템의 값. 앱 미리보기(BlogDesigns.tsx)도 이 표를 쓴다 ----------
const WH = "#FFFFFF";
export const PALETTE = {
  // 1 에디토리얼: 흑백과 가는 회색 선, 링크 파랑은 해시태그에만
  editorial: { canvas: WH, ink: "#000000", ink2: "#1A1A1A", muted: "#757575", hair: "#E0E0E0", soft: "#F5F5F5", link: "#057DBC" },
  // 2 사진 카드: 흰 면, 부드러운 그림자, 알약의 작은 점만 주황빛 빨강
  photocard: { canvas: WH, ink: "#222222", body: "#3F3F3F", muted: "#6A6A6A", hair: "#DDDDDD", soft: "#F7F7F7", dot: "#FF385C", pill: WH, onPill: "#222222" },
  // 3 사진 우선: 납작한 면, 알약의 작은 점만 빨강
  photofirst: { canvas: WH, ink: "#000000", body: "#33332E", muted: "#62625B", hair: "#DADAD3", tile: "#F6F6F3", dot: "#E60023", pill: WH, onPill: "#111111" },
  // 4 차분한 문서: 따뜻한 종이 위의 흰 카드, 색은 작은 점뿐(단계마다 돌아가며)
  calmdoc: { paper: "#F6F5F4", card: WH, ink: "#000000", ink2: "#31302E", muted: "#615D59", faint: "#A39E98", hair: "#E6E6E6", dots: ["#DD5B00", "#2A9D99", "#62AEF0", "#FF64C8", "#1AAE39"] },
  // 5 여백 갤러리: 흰 면과 연회색 면을 번갈아, 짙은 면은 팁에만, 파랑은 단계 번호와 해시태그
  gallery: { canvas: WH, parch: "#F5F5F7", ink: "#1D1D1F", muted: "#6E6E73", tile: "#272729", onTile: WH, onTileSoft: "#CCCCCC", hair: "#E0E0E0", divider: "#F0F0F0", blue: "#0066CC" },
  // 6 카페 메뉴판: 따뜻한 크림 바탕, 초록 제목, 짙은 초록 띠(팁), 금빛 라벨은 띠 위에만
  cafemenu: { canvas: "#F2F0EB", card: WH, text: "#212121", soft: "#6B6B6B", hair: "#E7E7E7", ceramic: "#EDEBE9", green: "#006241", greenLine: "#00754A", house: "#1E3932", gold: "#CBA258", onHouse: WH },
  // 7 색 블록: 검은 바탕, 민트 블록(첫 문장·단계 번호)과 보라 블록(팁·정보 알약), 가는 보라 세로선
  colorblock: { canvas: "#131313", white: WH, sec: "#949494", frame: "#313131", rail: "#3D00BF", uv: "#5200FF", body: "#E9E9E9", mint: "#3CFFD0", black: "#000000" },
  // 8 다크 플레이리스트: 어두운 카드, 초록 알약
  playlist: { canvas: "#121212", card: "#181818", mid: "#1F1F1F", white: WH, sec: "#CBCBCB", muted: "#B3B3B3", green: "#1ED760", black: "#000000" },
  // 9 큰 활자 포스터: 검정·흰색·연회색뿐
  poster: { canvas: WH, ink: "#111111", cloud: "#F5F5F5", charcoal: "#39393B", mute: "#707072", hair: "#CACACB" },
  // 10 종이 서재: 따뜻한 종이색, 크림 카드, 주황(코랄) 블록 + 그 진한 짝은 글자로
  paper: { canvas: "#FAF9F5", card: "#EFE9DE", ink: "#141413", body: "#3D3D3A", muted: "#6C6A64", hair: "#E6DFD8", hairCard: "#E8E0D2", coral: "#CC785C", coralDeep: "#A9583E", onCoral: "#141413" },
} as const;

/** 디자인마다 글자가 놓이는 (글자색, 바탕색, 무엇) 짝. 시험이 모두 4.5:1 이상인지 잰다(꾸밈 점·선은 글자가 아니라 뺀다) */
export function designContrastPairs(design: BlogDesign): [string, string, string][] {
  switch (design) {
    case "editorial": { const P = PALETTE.editorial; return [[P.ink, P.canvas, "제목/바탕"], [P.ink2, P.canvas, "본문/바탕"], [P.muted, P.canvas, "보조/바탕"], [P.ink2, P.soft, "팁/연회색"], [P.link, P.canvas, "해시태그/바탕"]]; }
    case "photocard": { const P = PALETTE.photocard; return [[P.ink, P.canvas, "제목/바탕"], [P.body, P.canvas, "본문/바탕"], [P.body, P.soft, "팁/연회색"], [P.muted, P.canvas, "보조/바탕"], [P.onPill, P.pill, "배지 글자"]]; }
    case "photofirst": { const P = PALETTE.photofirst; return [[P.ink, P.canvas, "제목/바탕"], [P.body, P.canvas, "본문/바탕"], [P.body, P.tile, "본문/타일"], [P.ink, P.tile, "칩 글자/타일"], [P.muted, P.canvas, "보조/바탕"], [P.muted, P.tile, "태그/타일"], [P.onPill, P.pill, "알약 글자"]]; }
    case "calmdoc": { const P = PALETTE.calmdoc; return [[P.ink, P.card, "제목/카드"], [P.ink2, P.card, "본문/카드"], [P.muted, P.card, "보조/카드"], [P.ink2, P.paper, "팁/종이"]]; }
    case "gallery": { const P = PALETTE.gallery; return [[P.ink, P.canvas, "제목/흰 면"], [P.ink, P.parch, "제목/연회색 면"], [P.muted, P.canvas, "보조/흰 면"], [P.muted, P.parch, "보조/연회색 면"], [P.blue, P.canvas, "번호·태그/흰 면"], [P.blue, P.parch, "번호/연회색 면"], [P.onTile, P.tile, "팁/짙은 면"], [P.onTileSoft, P.tile, "팁 라벨/짙은 면"]]; }
    case "cafemenu": { const P = PALETTE.cafemenu; return [[P.text, P.card, "본문/카드"], [P.soft, P.card, "보조/카드"], [P.soft, P.canvas, "보조/크림"], [P.green, P.canvas, "초록 제목/크림"], [P.green, P.card, "초록 제목/카드"], [P.greenLine, P.card, "알약 글자/카드"], [P.greenLine, P.canvas, "태그/크림"], [P.onHouse, P.house, "팁/초록 띠"], [P.gold, P.house, "팁 라벨/초록 띠"]]; }
    case "colorblock": { const P = PALETTE.colorblock; return [[P.white, P.canvas, "제목/바탕"], [P.body, P.canvas, "본문/바탕"], [P.sec, P.canvas, "보조/바탕"], [P.mint, P.canvas, "태그/바탕"], [P.black, P.mint, "민트 블록 글자"], [P.white, P.uv, "보라 블록 글자"]]; }
    case "playlist": { const P = PALETTE.playlist; return [[P.white, P.card, "제목/카드"], [P.sec, P.card, "본문/카드"], [P.muted, P.card, "보조/카드"], [P.muted, P.canvas, "보조/바탕"], [P.white, P.canvas, "제목/바탕"], [P.sec, P.mid, "알약 글자/알약"], [P.black, P.green, "초록 알약 글자"]]; }
    case "poster": { const P = PALETTE.poster; return [[P.ink, P.canvas, "제목/바탕"], [P.charcoal, P.canvas, "본문/바탕"], [P.mute, P.canvas, "보조/바탕"], [P.ink, P.cloud, "제목/구름"], [P.charcoal, P.cloud, "본문/구름"], [P.canvas, P.ink, "번호 블록 글자"]]; }
    case "paper": { const P = PALETTE.paper; return [[P.ink, P.canvas, "제목/바탕"], [P.body, P.canvas, "본문/바탕"], [P.muted, P.canvas, "보조/바탕"], [P.body, P.card, "본문·태그/카드"], [P.ink, P.card, "알약 글자/카드"], [P.coralDeep, P.canvas, "번호/바탕"], [P.onCoral, P.coral, "주황 블록 글자"]]; }
  }
}

// ---------- 글 다듬기 도우미 (postdeco.ts 와 같은 이스케이프) ----------
const esc = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const lines = (t: string) => esc(t).replace(/\n/g, "<br>");
/** "🛒 [재료 준비]" → 이모지 "🛒" 와 이름 "재료 준비". 모양이 다르면 통째로 이름. */
export const splitHead = (h: string) => { const m = /^(\S+)\s+\[(.+)\]$/.exec(h.trim()); return m ? { icon: m[1], label: m[2] } : { icon: "", label: h.trim() }; };
const tagList = (t: string) => t.split(/\s+/).filter(Boolean);
const tagSpans = (t: string) => tagList(t).map((x) => `<span style="white-space:nowrap">${esc(x)}</span>`).join(" ");
/** "소고기(불고기용) 300g" → 이름 "소고기(불고기용)" · 양 "300g". 숫자로 시작하는 낱말이 둘째 낱말부터 있으면 거기서부터 양, 없으면 통째로 이름. */
export function splitQty(x: string): { name: string; qty: string } {
  const w = x.trim().split(/\s+/);
  for (let i = 1; i < w.length; i++) if (/^[\d½¼¾]/.test(w[i])) return { name: w.slice(0, i).join(" "), qty: w.slice(i).join(" ") };
  return { name: x.trim(), qty: "" };
}

/** 사진이 세로로 긴가(높이가 너비보다 큼). 정사각형이나 잴 수 없는 사진은 아니다 */
export const isPortrait = (w: number, h: number) => w > 0 && h > w;

// -546: "https://youtube.com/shorts/<id>" → the id, or "" when it is not a YouTube address
export function youtubeId(url: string | undefined): string {
  const m = /(?:youtube\.com\/(?:shorts\/|watch\?v=|embed\/)|youtu\.be\/)([A-Za-z0-9_-]{6,20})/.exec(url || "");
  return m ? m[1] : "";
}
// 숏폼 9:16 재생기: 글 맨 앞쪽(소개 바로 뒤)에 가운데로. Blogger 는 youtube.com 의 iframe 만 남긴다.
function embed(url: string | undefined, o: { margin: string; label: string; radius: number }): string {
  const id = youtubeId(url);
  if (!id) return "";
  return `<div style="margin:${o.margin};text-align:center"><p style="${o.label}">숏폼으로 먼저 보기</p>` +
    `<iframe width="315" height="560" src="https://www.youtube.com/embed/${id}" title="숏폼" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen style="max-width:100%;border-radius:${o.radius}px"></iframe></div>`;
}

// 글꼴: 앞은 오픈 글꼴, 뒤는 기기 기본(한글은 기기의 한글 글꼴이 맡는다). Blogger 글에는 글꼴 파일을 넣을 수 없어 실제로는 기기 글꼴로 보인다.
const SANS = "'Inter','Noto Sans KR','Malgun Gothic',system-ui,sans-serif";
const MANROPE = "'Manrope','Inter','Noto Sans KR','Malgun Gothic',system-ui,sans-serif";
const SERIF_D = "'Playfair Display','Noto Serif KR','Noto Serif CJK KR','Nanum Myeongjo','Batang',serif";
const SERIF_B = "'Lora','Source Serif 4','Noto Serif KR','Noto Serif CJK KR','Nanum Myeongjo','Batang',serif";
const ANTON = "'Anton','Noto Sans KR','Malgun Gothic',Impact,sans-serif";
const BEBAS = "'Bebas Neue','Noto Sans KR','Malgun Gothic',Impact,sans-serif";
const GROTESK = "'Space Grotesk','Noto Sans KR','Malgun Gothic',system-ui,sans-serif";
const SPMONO = "'Space Mono','Noto Sans KR','Malgun Gothic',ui-monospace,monospace";
const GARAMOND = "'Cormorant Garamond','Noto Serif KR','Noto Serif CJK KR','Nanum Myeongjo','Batang',Georgia,serif";
const LNUM = "font-variant-numeric:lining-nums;font-feature-settings:'lnum' 1;";   // 같은 높이 숫자
const FLOW = "word-break:keep-all;overflow-wrap:break-word;text-wrap:pretty";   // 낱말 단위 줄바꿈

type Ctx = { has: boolean[]; portrait: boolean; shortUrl?: string };
const photoCount = (c: Ctx) => c.has.filter(Boolean).length;

// =====================================================================================================================
// 1. 에디토리얼 (WIRED 참고): 모서리 0, 그림자 없음, 1px 선, 명조 본문과 큰 명조 단계 제목, 작은 대문자 라벨, 사진은 칼럼 폭 가득
// =====================================================================================================================
function editorial(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.editorial, out: string[] = [];
  let n = 0;
  const label = (h: string) => `<h2 style="margin:40px 0 16px;padding:14px 0 0;border:0;border-top:1px solid ${P.hair};font-family:${SANS};font-size:12px;line-height:1.4;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:${P.ink}">${esc(splitHead(h).label)}</h2>`;
  out.push(`<p style="margin:0 0 14px;font-family:${SERIF_B};font-size:19px;line-height:1.47;font-weight:400;color:${P.ink2}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0 0 20px;font-family:${SANS};font-size:13px;line-height:1.6;color:${P.muted}">${lines(t)}</p>`).join("") +
    (doc.metaLine ? `<div style="margin:0;padding:12px 0 0;border-top:1px solid ${P.hair};font-family:${SANS};font-size:12px;line-height:1.5;font-weight:700;letter-spacing:.06em;color:${P.muted}">${esc(doc.metaLine)}</div>` : ""));
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:12px;line-height:1.4;font-weight:700;letter-spacing:.1em;color:${P.ink}`, radius: 0 }));
  if (doc.ingr.length) {
    out.push(label(doc.heads.ingr));
    out.push(doc.ingr.map((x) => `<p style="margin:0;padding:12px 0;border-bottom:1px solid ${P.hair};font-family:${SERIF_B};font-size:16px;line-height:24px;color:${P.ink2}">${esc(x)}</p>`).join(""));
  }
  out.push(label(doc.heads.steps));
  const last = doc.steps.length - 1;
  doc.steps.forEach((s, i) => {
    const photo = c.has[i] ? `<div style="margin:0 ${c.portrait ? "auto" : "0"} 18px;${c.portrait ? "width:62%;" : ""}line-height:0;font-size:0"><img src='#${n++}' /></div>` : "";
    out.push(`<div style="margin:0;padding:0 0 ${i === last ? 0 : 32}px;${i === last ? "" : `margin-bottom:32px;border-bottom:1px solid ${P.hair}`}">` +
      `<div style="font-family:${SANS};font-size:12px;line-height:1.4;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:${P.ink}">${esc(s.no)}</div>` +
      `<h3 style="margin:6px 0 16px;padding:0;border:0;font-family:${SERIF_D};font-size:26px;line-height:1.15;font-weight:400;letter-spacing:-.01em;text-wrap:balance;color:${P.ink}">${esc(s.label)}</h3>` +
      photo + `<p style="margin:0;font-family:${SERIF_B};font-size:16px;line-height:24px;color:${P.ink2}">${lines(s.body)}</p></div>`);
  });
  if (doc.tip) {
    out.push(label(doc.heads.tip));
    out.push(`<div style="margin:0;padding:20px;background:${P.soft}"><p style="margin:0;font-family:${SERIF_B};font-size:19px;line-height:1.47;color:${P.ink2}">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<div style="margin:48px 0 0;padding:24px 0 0;border-top:1px solid ${P.hair};text-align:center"><p style="margin:0 0 12px;font-family:${SERIF_D};font-size:22px;line-height:1.25;font-weight:400;color:${P.ink}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;font-family:${SANS};font-size:12px;line-height:1.9;color:${P.link}">${tagSpans(doc.tags)}</p>` : "") + `</div>`);
  return `<div style="background:${P.canvas};color:${P.ink2};max-width:640px;margin:0 auto;padding:4px 0 8px;font-family:${SERIF_B};font-size:16px;line-height:24px;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 2. 사진 카드 (Airbnb 참고): 4px 단위 여백, 카드 14px, 사진 판 14px, 알약 배지를 사진 위 왼쪽에, 그림자는 한 단계(세 겹)
// =====================================================================================================================
function photocard(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.photocard, out: string[] = [];
  let n = 0;
  const SH = "rgba(0,0,0,.02) 0 0 0 1px,rgba(0,0,0,.04) 0 2px 6px 0,rgba(0,0,0,.1) 0 4px 8px 0";
  const h = (t: string, top = 32) => `<h2 style="margin:${top}px 0 16px;padding:0;border:0;font-family:${SANS};font-size:22px;line-height:1.25;font-weight:500;letter-spacing:-.01em;color:${P.ink}">${esc(splitHead(t).label)}</h2>`;
  const card = (inner: string) => `<div style="background:${P.canvas};border-radius:14px;overflow:hidden;margin:0 0 24px;box-shadow:${SH}">${inner}</div>`;
  const dot = `<span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:${P.dot};margin-right:6px;vertical-align:1px"></span>`;
  const pillAbs = (t: string) => `<span style="position:absolute;left:12px;top:12px;display:inline-block;max-width:calc(100% - 24px);background:${P.pill};color:${P.onPill};border-radius:9999px;padding:6px 12px;font-family:${SANS};font-size:12px;line-height:1.3;font-weight:600;box-shadow:rgba(0,0,0,.08) 0 1px 3px 0,rgba(0,0,0,.1) 0 1px 2px 0">${dot}${esc(t)}</span>`;
  const pillInline = (t: string) => `<span style="display:inline-block;margin:0 0 12px;border:1px solid ${P.hair};border-radius:9999px;padding:5px 12px;font-family:${SANS};font-size:12px;line-height:1.3;font-weight:600;color:${P.ink}">${dot}${esc(t)}</span>`;
  out.push(`<div style="margin:0 0 8px">${doc.meta.map((m) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:6px 14px;border:1px solid ${P.hair};border-radius:9999px;font-family:${SANS};font-size:13px;line-height:1.4;font-weight:500;color:${P.ink}">${esc(m)}</span>`).join("")}</div>` +
    `<p style="margin:8px 0 8px;font-family:${SANS};font-size:22px;line-height:1.3;font-weight:500;letter-spacing:-.01em;color:${P.ink}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:14px;line-height:1.43;color:${P.muted}">${lines(t)}</p>`).join(""));
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:14px;line-height:1.4;font-weight:600;color:${P.ink}`, radius: 14 }));
  if (doc.ingr.length) {
    out.push(h(doc.heads.ingr));
    out.push(card(`<div style="padding:4px 20px">${doc.ingr.map((x, i) => `<p style="margin:0;padding:14px 0;${i ? `border-top:1px solid ${P.hair};` : ""}font-family:${SANS};font-size:16px;line-height:1.5;color:${P.body}">${esc(x)}</p>`).join("")}</div>`));
  }
  out.push(h(doc.heads.steps));
  doc.steps.forEach((s, i) => {
    const text = `<h3 style="margin:0 0 4px;padding:0;border:0;font-family:${SANS};font-size:18px;line-height:1.3;font-weight:500;letter-spacing:-.01em;color:${P.ink}">${esc(s.label)}</h3><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.body}">${lines(s.body)}</p>`;
    if (c.has[i]) {
      // 세로 사진은 배지가 사진 모서리에 붙도록 사진 틀 안에 둔다(가로 사진은 카드 맨 위 모서리)
      const plate = c.portrait
        ? `<div style="position:relative;line-height:0;font-size:0;background:${P.soft};text-align:center;padding:12px 0"><div style="position:relative;display:inline-block;width:56%;vertical-align:top;border-radius:14px;overflow:hidden"><img src='#${n++}' />${pillAbs(s.no)}</div></div>`
        : `<div style="position:relative;line-height:0;font-size:0;background:${P.soft};text-align:center"><img src='#${n++}' />${pillAbs(s.no)}</div>`;
      out.push(card(`${plate}<div style="padding:16px 16px 20px">${text}</div>`));
    } else {
      out.push(card(`<div style="padding:20px 16px">${pillInline(s.no)}${text}</div>`));
    }
  });
  if (doc.tip) {
    out.push(h(doc.heads.tip));
    out.push(`<div style="background:${P.soft};border-radius:14px;padding:20px;margin:0 0 24px"><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.body}">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:32px 0 12px;text-align:center;font-family:${SANS};font-size:16px;line-height:1.5;font-weight:500;color:${P.ink}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:4px 12px;border:1px solid ${P.hair};border-radius:9999px;font-family:${SANS};font-size:13px;line-height:1.4;color:${P.muted}">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.canvas};color:${P.body};max-width:640px;margin:0 auto;padding:4px 4px 8px;font-family:${SANS};font-size:16px;line-height:1.5;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 3. 사진 우선 (Pinterest 참고): 모서리는 모두 16px(맨 위 큰 사진 32px), 사진 위 알약 라벨, 그림자 없이 납작하게
// =====================================================================================================================
function photofirst(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.photofirst, out: string[] = [];
  let n = 0;
  const total = photoCount(c);
  const h = (t: string) => `<h2 style="margin:40px 0 16px;padding:0;border:0;font-family:${MANROPE};font-size:28px;line-height:1.2;font-weight:700;letter-spacing:-1px;color:${P.ink}">${esc(splitHead(t).label)}</h2>`;
  const dot = `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${P.dot};margin-right:7px;vertical-align:1px"></span>`;
  const pill = (s: { no: string; label: string }, abs: boolean) => `<span style="${abs ? "position:absolute;left:12px;top:12px;max-width:calc(100% - 24px);" : "margin:0 0 12px;"}display:inline-block;background:${P.pill};color:${P.onPill};border-radius:9999px;padding:8px 14px;font-family:${SANS};font-size:13px;line-height:1.3;font-weight:700">${dot}${esc(s.no)} · ${esc(s.label)}</span>`;
  // 맨 위 큰 사진: 마지막 사진을 한 번 더 쓴다(사진 자리표를 두 번 써도 서버가 둘 다 바꾼다). 사진이 하나도 없으면 없다.
  if (total) out.push(`<div style="margin:0 ${c.portrait ? "auto" : "0"} 24px;${c.portrait ? "width:72%;" : ""}border-radius:32px;overflow:hidden;line-height:0;font-size:0"><img src='#${total - 1}' /></div>`);
  out.push(`<p style="margin:0 0 12px;font-family:${MANROPE};font-size:22px;line-height:1.25;font-weight:600;color:${P.ink}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0 0 16px;font-family:${SANS};font-size:14px;line-height:1.4;color:${P.muted}">${lines(t)}</p>`).join("") +
    `<div style="margin:0">${doc.meta.map((m) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:8px 14px;border-radius:16px;background:${P.tile};font-family:${SANS};font-size:14px;line-height:1.2;font-weight:600;color:${P.ink}">${esc(m)}</span>`).join("")}</div>`);
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:14px;line-height:1.4;font-weight:700;color:${P.ink}`, radius: 16 }));
  if (doc.ingr.length) {
    out.push(h(doc.heads.ingr));
    out.push(`<div style="margin:0">${doc.ingr.map((x) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:10px 16px;border-radius:16px;background:${P.tile};font-family:${SANS};font-size:16px;line-height:1.3;font-weight:500;color:${P.ink}">${esc(x)}</span>`).join("")}</div>`);
  }
  out.push(h(doc.heads.steps));
  doc.steps.forEach((s, i) => {
    const body = `<p style="margin:12px 4px 0;font-family:${SANS};font-size:16px;line-height:1.4;color:${P.body}">${lines(s.body)}</p>`;
    if (c.has[i]) {
      out.push(`<div style="margin:0 0 32px"><div style="position:relative;margin:0 ${c.portrait ? "auto" : "0"};${c.portrait ? "width:72%;" : ""}border-radius:16px;overflow:hidden;line-height:0;font-size:0"><img src='#${n++}' />${pill(s, true)}</div>${body}</div>`);
    } else {
      out.push(`<div style="margin:0 0 32px;padding:16px;border-radius:16px;background:${P.tile}">${pill(s, false)}<p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.4;color:${P.body}">${lines(s.body)}</p></div>`);
    }
  });
  if (doc.tip) {
    out.push(h(doc.heads.tip));
    out.push(`<div style="margin:0;padding:20px;border-radius:16px;background:${P.tile}"><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.4;color:${P.body}">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:48px 0 16px;text-align:center;font-family:${MANROPE};font-size:22px;line-height:1.25;font-weight:700;letter-spacing:-.5px;color:${P.ink}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:6px 12px;border-radius:16px;background:${P.tile};font-family:${SANS};font-size:13px;line-height:1.3;color:${P.muted}">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.canvas};color:${P.body};max-width:640px;margin:0 auto;padding:4px 0 8px;font-family:${SANS};font-size:16px;line-height:1.4;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 4. 차분한 문서 (Notion 참고): 따뜻한 종이 위의 흰 카드, 작은 라벨과 색 점, 4px 체크 칸 재료, 여백으로 구분, 사진 12px + 가는 테두리
// =====================================================================================================================
function calmdoc(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.calmdoc, out: string[] = [];
  let n = 0;
  const dotOf = (i: number) => P.dots[i % P.dots.length];
  const dot = (i: number) => `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${dotOf(i)};margin-right:8px;vertical-align:1px"></span>`;
  const eyebrow = (t: string, i: number, extra = "") => `<div style="margin:0;font-family:${SANS};font-size:12px;line-height:1.33;font-weight:600;letter-spacing:.125px;color:${P.muted};${extra}">${dot(i)}${esc(t)}</div>`;
  const h = (t: string) => `<h2 style="margin:48px 0 16px;padding:0;border:0;font-family:${SANS};font-size:26px;line-height:1.23;font-weight:700;letter-spacing:-.625px;color:${P.ink}">${esc(splitHead(t).label)}</h2>`;
  out.push(eyebrow(doc.metaLine || "", 0, "margin-bottom:12px") +
    `<p style="margin:0 0 8px;font-family:${SANS};font-size:20px;line-height:1.4;font-weight:600;letter-spacing:-.125px;color:${P.ink}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:15px;line-height:1.33;color:${P.muted}">${lines(t)}</p>`).join(""));
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:12px;line-height:1.33;font-weight:600;letter-spacing:.125px;color:${P.muted}`, radius: 12 }));
  if (doc.ingr.length) {
    out.push(h(doc.heads.ingr));
    out.push(`<table style="width:100%;border-collapse:collapse;margin:0"><tbody>${doc.ingr.map((x) =>
      `<tr><td style="width:28px;padding:10px 0 0;border:0;vertical-align:top"><span style="display:block;width:16px;height:16px;box-sizing:border-box;border:1.5px solid ${P.faint};border-radius:4px"></span></td><td style="padding:6px 0;border:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.ink2}">${esc(x)}</td></tr>`).join("")}</tbody></table>`);
  }
  out.push(h(doc.heads.steps));
  const last = doc.steps.length - 1;
  doc.steps.forEach((s, i) => {
    const photo = c.has[i] ? `<div style="margin:12px ${c.portrait ? "auto" : "0"} 12px;${c.portrait ? "width:56%;" : ""}border:1px solid ${P.hair};border-radius:12px;overflow:hidden;line-height:0;font-size:0"><img src='#${n++}' /></div>` : `<div style="height:8px"></div>`;
    out.push(`<div style="margin:0 0 ${i === last ? 0 : 40}px">${eyebrow(s.no, i, "text-transform:uppercase")}` +
      `<h3 style="margin:8px 0 0;padding:0;border:0;font-family:${SANS};font-size:20px;line-height:1.4;font-weight:600;letter-spacing:-.125px;color:${P.ink}">${esc(s.label)}</h3>` +
      photo + `<p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.ink2}">${lines(s.body)}</p></div>`);
  });
  if (doc.tip) {
    out.push(h(doc.heads.tip));
    out.push(`<div style="margin:0;padding:16px 18px;border-radius:12px;background:${P.paper}"><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.ink2}">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:56px 0 12px;text-align:center;font-family:${SANS};font-size:15px;line-height:1.5;color:${P.muted}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 6px;padding:2px 8px;border:1px solid ${P.hair};border-radius:4px;font-family:${SANS};font-size:12px;line-height:1.5;color:${P.muted}">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.paper};max-width:640px;margin:0 auto;padding:8px;border-radius:12px"><div style="background:${P.card};border:1px solid ${P.hair};border-radius:12px;padding:24px 18px 28px;color:${P.ink2};font-family:${SANS};font-size:16px;line-height:1.5;${FLOW}">${out.join("")}</div></div>`;
}

// =====================================================================================================================
// 5. 여백 갤러리 (Apple 참고): 흰 면과 연회색 면을 번갈아 깐 큰 화면, 사진은 폭 가득, 굵고 또렷한 제목, 짙은 면의 팁
// =====================================================================================================================
function gallery(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.gallery, out: string[] = [];
  let n = 0;
  const T = "-.374px";
  const tile = (bg: string, inner: string, pad = "56px 20px") => `<div style="background:${bg};padding:${pad}">${inner}</div>`;
  const h2 = (t: string) => `<h2 style="margin:0 0 24px;padding:0;border:0;font-family:${SANS};font-size:40px;line-height:1.1;font-weight:600;letter-spacing:-.28px;color:${P.ink}">${esc(splitHead(t).label)}</h2>`;
  out.push(tile(P.canvas, `<p style="margin:0 0 20px;font-family:${SANS};font-size:14px;line-height:1.43;letter-spacing:-.224px;color:${P.muted}">${esc(doc.metaLine)}</p>` +
    `<p style="margin:0 0 16px;font-family:${SANS};font-size:21px;line-height:1.19;font-weight:600;letter-spacing:.231px;color:${P.ink}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:14px;line-height:1.43;letter-spacing:-.224px;color:${P.muted}">${lines(t)}</p>`).join("") +
    embed(c.shortUrl, { margin: "32px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:14px;line-height:1.43;font-weight:600;letter-spacing:-.224px;color:${P.ink}`, radius: 18 }), "56px 20px 48px"));
  if (doc.ingr.length) {
    out.push(tile(P.parch, h2(doc.heads.ingr) + `<div style="background:${P.canvas};border:1px solid ${P.hair};border-radius:18px;padding:8px 24px">${doc.ingr.map((x, i) =>
      `<p style="margin:0;padding:14px 0;${i ? `border-top:1px solid ${P.divider};` : ""}font-family:${SANS};font-size:17px;line-height:1.47;letter-spacing:${T};color:${P.ink}">${esc(x)}</p>`).join("")}</div>`));
  }
  out.push(tile(P.canvas, h2(doc.heads.steps), "56px 20px 0"));
  doc.steps.forEach((s, i) => {
    const bg = i % 2 === 0 ? P.canvas : P.parch;
    const photo = c.has[i]
      ? (c.portrait
        ? `<div style="margin:0 auto 32px;width:56%;border-radius:18px;overflow:hidden;line-height:0;font-size:0;box-shadow:rgba(0,0,0,.22) 3px 5px 30px 0"><img src='#${n++}' /></div>`
        : `<div style="margin:0 -20px 32px;line-height:0;font-size:0"><img src='#${n++}' /></div>`)
      : "";
    const pad = c.has[i] && !c.portrait ? "0 20px 56px" : "56px 20px";
    out.push(tile(bg, photo +
      `<p style="margin:0 0 8px;font-family:${SANS};font-size:14px;line-height:1.43;font-weight:600;letter-spacing:-.224px;color:${P.blue}">${esc(s.no)}</p>` +
      `<h3 style="margin:0 0 12px;padding:0;border:0;font-family:${SANS};font-size:28px;line-height:1.14;font-weight:600;letter-spacing:.196px;color:${P.ink}">${esc(s.label)}</h3>` +
      `<p style="margin:0;font-family:${SANS};font-size:17px;line-height:1.47;letter-spacing:${T};color:${P.ink}">${lines(s.body)}</p>`, pad));
  });
  if (doc.tip) {
    out.push(tile(P.tile, `<p style="margin:0 0 16px;font-family:${SANS};font-size:14px;line-height:1.43;font-weight:600;letter-spacing:-.224px;color:${P.onTileSoft}">${esc(splitHead(doc.heads.tip).label)}</p>` +
      `<p style="margin:0;font-family:${SANS};font-size:28px;line-height:1.14;font-weight:400;letter-spacing:.196px;color:${P.onTile}">${lines(doc.tip)}</p>`));
  }
  out.push(tile(P.canvas, `<p style="margin:0 0 16px;text-align:center;font-family:${SANS};font-size:21px;line-height:1.19;font-weight:600;letter-spacing:.231px;color:${P.ink}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center;font-family:${SANS};font-size:14px;line-height:1.7;letter-spacing:-.224px;color:${P.blue}">${tagSpans(doc.tags)}</p>` : ""), "56px 20px 48px"));
  return `<div style="background:${P.canvas};max-width:640px;margin:0 auto;font-family:${SANS};font-size:17px;line-height:1.47;letter-spacing:${T};color:${P.ink};${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 6. 카페 메뉴판 (Starbucks 참고): 따뜻한 크림 바탕 위 흰 카드(12px), 재료는 영양 정보표처럼 이름·양, 번호는 50px 알약, 팁은 짙은 초록 띠
// =====================================================================================================================
function cafemenu(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.cafemenu, out: string[] = [];
  let n = 0;
  const SH = "0 0 .5px 0 rgba(0,0,0,.14),0 1px 1px 0 rgba(0,0,0,.24)";
  const card = (inner: string) => `<div style="background:${P.card};border-radius:12px;overflow:hidden;margin:0 0 16px;box-shadow:${SH}">${inner}</div>`;
  const h2 = (t: string) => `<h2 style="margin:32px 0 16px;padding:0;border:0;font-family:${SANS};font-size:24px;line-height:1.5;font-weight:600;letter-spacing:-.16px;color:${P.green}">${esc(splitHead(t).label)}</h2>`;
  const pill = (t: string) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:4px 12px;border:1px solid ${P.greenLine};border-radius:50px;font-family:${SANS};font-size:13px;line-height:1.5;font-weight:700;letter-spacing:.5px;color:${P.greenLine}">${esc(t)}</span>`;
  out.push(card(`<div style="padding:24px 20px 20px">${doc.meta.map(pill).join("")}` +
    `<p style="margin:8px 0 12px;font-family:${SANS};font-size:24px;line-height:1.5;font-weight:600;letter-spacing:-.16px;color:${P.green}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:14px;line-height:1.5;letter-spacing:-.01em;color:${P.soft}">${lines(t)}</p>`).join("") + `</div>`));
  out.push(embed(c.shortUrl, { margin: "8px 0 16px", label: `margin:0 0 8px;font-family:${SANS};font-size:13px;line-height:1.5;font-weight:700;letter-spacing:.325px;color:${P.green}`, radius: 12 }));
  if (doc.ingr.length) {
    out.push(h2(doc.heads.ingr));
    out.push(card(`<div style="padding:4px 20px"><table style="width:100%;border-collapse:collapse;margin:0"><tbody>${doc.ingr.map((x, i) => {
      const q = splitQty(x), bt = i ? `border-top:1px solid ${P.hair};` : "";
      return `<tr><td style="padding:14px 0;border:0;${bt}font-family:${SANS};font-size:16px;line-height:1.5;color:${P.text}">${esc(q.name)}</td><td style="padding:14px 0 14px 12px;border:0;${bt}text-align:right;white-space:nowrap;font-family:${SANS};font-size:16px;line-height:1.5;font-weight:700;color:${P.text}">${esc(q.qty)}</td></tr>`;
    }).join("")}</tbody></table></div>`));
  }
  out.push(h2(doc.heads.steps));
  doc.steps.forEach((s, i) => {
    const text = `<div style="padding:16px 20px 20px">${pill(s.no)}<h3 style="margin:4px 0 6px;padding:0;border:0;font-family:${SANS};font-size:19px;line-height:1.5;font-weight:600;letter-spacing:-.16px;color:${P.text}">${esc(s.label)}</h3><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;letter-spacing:-.01em;color:${P.text}">${lines(s.body)}</p></div>`;
    if (c.has[i]) {
      const plate = c.portrait
        ? `<div style="background:${P.ceramic};text-align:center;padding:12px 0;line-height:0;font-size:0"><div style="display:inline-block;width:56%;vertical-align:top;border-radius:12px;overflow:hidden"><img src='#${n++}' /></div></div>`
        : `<div style="line-height:0;font-size:0"><img src='#${n++}' /></div>`;
      out.push(card(plate + text));
    } else {
      out.push(card(text));
    }
  });
  if (doc.tip) {
    out.push(`<div style="background:${P.house};border-radius:12px;padding:28px 24px;margin:32px 0 16px"><p style="margin:0 0 12px;font-family:${SANS};font-size:13px;line-height:1.5;font-weight:700;letter-spacing:.325px;text-transform:uppercase;color:${P.gold}">${esc(splitHead(doc.heads.tip).label)}</p>` +
      `<p style="margin:0;font-family:${SERIF_B};font-size:22px;line-height:1.4;color:${P.onHouse}">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:40px 8px 16px;text-align:center;font-family:${SANS};font-size:24px;line-height:1.5;font-weight:600;letter-spacing:-.16px;color:${P.green}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:4px 12px;border:1px solid ${P.greenLine};border-radius:50px;font-family:${SANS};font-size:13px;line-height:1.5;font-weight:600;color:${P.greenLine}">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.canvas};color:${P.text};max-width:640px;margin:0 auto;padding:16px 16px 12px;border-radius:12px;font-family:${SANS};font-size:16px;line-height:1.5;letter-spacing:-.01em;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 7. 색 블록 (The Verge 참고): 검은 바탕, 굵은 색 블록, 고정폭 대문자 라벨, 가는 세로선 타임라인, 사진은 가는 테두리. 어두운 면만 있는 시스템
// =====================================================================================================================
function colorblock(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.colorblock, out: string[] = [];
  let n = 0;
  const mono = (extra = "") => `font-family:${SPMONO};font-size:11px;line-height:1.4;letter-spacing:.1em;text-transform:uppercase;${extra}`;
  const label = (t: string) => `<h2 style="margin:40px 0 16px;padding:12px 0 0;border:0;border-top:1px solid ${P.white};${mono(`font-size:12px;font-weight:700;letter-spacing:.15em;color:${P.white}`)}">${esc(splitHead(t).label)}</h2>`;
  out.push(`<div style="margin:0 0 16px;${mono(`color:${P.sec}`)}">${esc(doc.metaLine)}</div>` +
    `<div style="margin:0 0 16px;padding:24px 20px 28px;border-radius:24px;background:${P.mint};color:${P.black}"><p style="margin:0;font-family:${GROTESK};font-size:30px;line-height:1.2;font-weight:700;letter-spacing:-.01em">${lines(doc.intro[0] ?? "")}</p></div>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0 0 16px;font-family:${GROTESK};font-size:13px;line-height:1.6;color:${P.sec}">${lines(t)}</p>`).join("") +
    `<div style="margin:0">${doc.meta.map((m) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:4px 12px;border-radius:20px;background:${P.uv};color:${P.white};${mono("font-weight:700;letter-spacing:.08em")}">${esc(m)}</span>`).join("")}</div>`);
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;${mono(`font-weight:700;color:${P.white}`)}`, radius: 20 }));
  if (doc.ingr.length) {
    out.push(label(doc.heads.ingr));
    out.push(`<div style="border:1px solid ${P.white};border-radius:20px;padding:4px 20px">${doc.ingr.map((x, i) => `<p style="margin:0;padding:14px 0;${i ? `border-top:1px solid ${P.frame};` : ""}font-family:${GROTESK};font-size:16px;line-height:1.5;font-weight:500;color:${P.white}">${esc(x)}</p>`).join("")}</div>`);
  }
  out.push(label(doc.heads.steps));
  const last = doc.steps.length - 1;
  doc.steps.forEach((s, i) => {
    const photo = c.has[i] ? `<div style="margin:0 ${c.portrait ? "auto" : "0"} 16px;${c.portrait ? "width:62%;" : ""}border:1px solid ${P.frame};border-radius:4px;overflow:hidden;line-height:0;font-size:0"><img src='#${n++}' /></div>` : "";
    out.push(`<div style="margin:0 0 0 6px;padding:0 0 ${i === last ? 0 : 36}px 20px;border-left:1px solid ${i === last ? "transparent" : P.rail}">` +
      `<span style="display:inline-block;margin:0 0 12px;padding:6px 12px 4px;border-radius:2px;background:${P.mint};color:${P.black};font-family:${ANTON};font-size:20px;line-height:1.1;letter-spacing:.04em;text-transform:uppercase">${esc(s.no)}</span>` +
      `<h3 style="margin:0 0 14px;padding:0;border:0;font-family:${GROTESK};font-size:24px;line-height:1.2;font-weight:700;color:${P.white}">${esc(s.label)}</h3>` +
      photo + `<p style="margin:0;font-family:${GROTESK};font-size:16px;line-height:1.6;font-weight:500;color:${P.body}">${lines(s.body)}</p></div>`);
  });
  if (doc.tip) {
    out.push(label(doc.heads.tip));
    out.push(`<div style="padding:28px 24px;border-radius:24px;background:${P.uv};color:${P.white}"><p style="margin:0;font-family:${GROTESK};font-size:22px;line-height:1.3;font-weight:700">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:48px 0 16px;text-align:center;font-family:${GROTESK};font-size:26px;line-height:1.25;font-weight:700;color:${P.white}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:4px 12px;border:1px solid ${P.mint};border-radius:40px;color:${P.mint};${mono("letter-spacing:.06em")}">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.canvas};color:${P.white};max-width:640px;margin:0 auto;padding:20px 16px 24px;border-radius:20px;font-family:${GROTESK};font-size:16px;line-height:1.6;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 8. 다크 플레이리스트 (Spotify 참고): 어두운 바탕의 둥근 카드, 재료는 곡목 목록처럼 이름·양, 앨범 카드 같은 단계 카드, 초록 알약. 어두운 면만 있는 시스템
// =====================================================================================================================
function playlist(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.playlist, out: string[] = [];
  let n = 0;
  const SHM = "rgba(0,0,0,.3) 0 8px 8px";
  const h2 = (t: string) => `<h2 style="margin:32px 0 12px;padding:0;border:0;font-family:${SANS};font-size:24px;line-height:1.3;font-weight:700;color:${P.white}">${esc(splitHead(t).label)}</h2>`;
  const card = (inner: string, pad = "12px") => `<div style="background:${P.card};border-radius:8px;padding:${pad};margin:0 0 16px;box-shadow:${SHM}">${inner}</div>`;
  const pill = (t: string) => `<span style="display:inline-block;margin:0 0 10px;padding:4px 12px;border-radius:500px;background:${P.green};color:${P.black};font-family:${SANS};font-size:12px;line-height:1.5;font-weight:700;letter-spacing:1.4px;text-transform:uppercase">${esc(t)}</span>`;
  out.push(`<div style="margin:0 0 12px">${doc.meta.map((m) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:8px 16px;border-radius:9999px;background:${P.mid};color:${P.sec};font-family:${SANS};font-size:12px;line-height:1.3;font-weight:700">${esc(m)}</span>`).join("")}</div>` +
    `<p style="margin:0 0 8px;font-family:${SANS};font-size:24px;line-height:1.3;font-weight:700;color:${P.white}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:14px;line-height:1.5;color:${P.muted}">${lines(t)}</p>`).join(""));
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:14px;line-height:1.5;font-weight:700;color:${P.white}`, radius: 8 }));
  if (doc.ingr.length) {
    out.push(h2(doc.heads.ingr));
    out.push(card(`<table style="width:100%;border-collapse:collapse;margin:0"><tbody>${doc.ingr.map((x) => {
      const q = splitQty(x);
      return `<tr><td style="padding:10px 4px;border:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.white}">${esc(q.name)}</td><td style="padding:10px 4px 10px 12px;border:0;text-align:right;white-space:nowrap;font-family:${SANS};font-size:14px;line-height:1.5;color:${P.muted}">${esc(q.qty)}</td></tr>`;
    }).join("")}</tbody></table>`, "8px 12px"));
  }
  out.push(h2(doc.heads.steps));
  doc.steps.forEach((s, i) => {
    const art = c.has[i]
      ? `<div style="${c.portrait ? "margin:0 auto 12px;width:56%;" : "margin:0 0 12px;"}border-radius:6px;overflow:hidden;line-height:0;font-size:0"><img src='#${n++}' /></div>` : "";
    out.push(card(art + `<div style="padding:4px 4px 6px">${pill(s.no)}<h3 style="margin:0 0 4px;padding:0;border:0;font-family:${SANS};font-size:18px;line-height:1.3;font-weight:600;color:${P.white}">${esc(s.label)}</h3><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.sec}">${lines(s.body)}</p></div>`));
  });
  if (doc.tip) {
    out.push(h2(doc.heads.tip));
    out.push(`<div style="background:${P.green};color:${P.black};border-radius:8px;padding:20px;margin:0 0 16px"><p style="margin:0;font-family:${SANS};font-size:18px;line-height:1.4;font-weight:600">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:40px 8px 16px;text-align:center;font-family:${SANS};font-size:24px;line-height:1.3;font-weight:700;color:${P.white}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:6px 14px;border-radius:9999px;background:${P.mid};color:${P.sec};font-family:${SANS};font-size:12px;line-height:1.3;font-weight:700">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.canvas};color:${P.sec};max-width:640px;margin:0 auto;padding:20px 16px 12px;border-radius:12px;font-family:${SANS};font-size:16px;line-height:1.5;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 9. 큰 활자 포스터 (Nike 참고): 직각 모서리, 사진은 폭 가득, 사진 위 굵은 번호 블록, 30px 칩, 얇은 선, 면 사이 8px 간격
// =====================================================================================================================
function poster(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.poster, out: string[] = [];
  let n = 0;
  const h2 = (t: string) => `<h2 style="margin:40px 16px 16px;padding:0;border:0;font-family:${SANS};font-size:32px;line-height:1.2;font-weight:500;color:${P.ink}">${esc(splitHead(t).label)}</h2>`;
  const chip = (t: string) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:8px 16px;border:1px solid ${P.hair};border-radius:30px;font-family:${SANS};font-size:14px;line-height:1.5;font-weight:500;color:${P.ink}">${esc(t)}</span>`;
  out.push(`<div style="padding:24px 16px 8px">${doc.meta.map(chip).join("")}` +
    `<p style="margin:12px 0 12px;font-family:${SANS};font-size:32px;line-height:1.2;font-weight:500;color:${P.ink}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:14px;line-height:1.5;font-weight:500;color:${P.mute}">${lines(t)}</p>`).join("") + `</div>`);
  out.push(embed(c.shortUrl, { margin: "16px 16px 0", label: `margin:0 0 8px;font-family:${SANS};font-size:16px;line-height:1.5;font-weight:500;color:${P.ink}`, radius: 0 }));
  if (doc.ingr.length) {
    out.push(h2(doc.heads.ingr));
    out.push(`<div style="margin:0 16px">${doc.ingr.map((x) => `<p style="margin:0;padding:14px 0;border-top:1px solid ${P.hair};font-family:${SANS};font-size:16px;line-height:1.5;font-weight:500;color:${P.ink}">${esc(x)}</p>`).join("")}<div style="border-top:1px solid ${P.hair}"></div></div>`);
  }
  out.push(h2(doc.heads.steps));
  doc.steps.forEach((s, i) => {
    const block = `position:absolute;left:0;bottom:0;display:block;padding:6px 16px 4px;background:${P.ink};color:${P.canvas};font-family:${BEBAS};font-size:44px;line-height:1;font-weight:400;letter-spacing:.01em;text-transform:uppercase`;
    const text = `<h3 style="margin:0 0 6px;padding:0;border:0;font-family:${SANS};font-size:24px;line-height:1.2;font-weight:500;color:${P.ink}">${esc(s.label)}</h3><p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.5;color:${P.charcoal}">${lines(s.body)}</p>`;
    if (c.has[i]) {
      const photo = c.portrait
        ? `<div style="background:${P.cloud};text-align:center;padding:16px 0;line-height:0;font-size:0"><div style="position:relative;display:inline-block;width:72%;vertical-align:top"><img src='#${n++}' /><span style="${block}">${esc(s.no)}</span></div></div>`
        : `<div style="position:relative;line-height:0;font-size:0"><img src='#${n++}' /><span style="${block}">${esc(s.no)}</span></div>`;
      out.push(`<div style="margin:0 0 8px">${photo}<div style="padding:16px 16px 24px">${text}</div></div>`);
    } else {
      out.push(`<div style="margin:0 0 8px;background:${P.cloud};padding:16px 16px 24px"><div style="margin:0 0 8px;font-family:${BEBAS};font-size:64px;line-height:.95;font-weight:400;text-transform:uppercase;color:${P.ink}">${esc(s.no)}</div>${text}</div>`);
    }
  });
  if (doc.tip) {
    out.push(`<div style="margin:32px 0 0;background:${P.cloud};padding:32px 16px"><p style="margin:0 0 12px;font-family:${SANS};font-size:16px;line-height:1.75;font-weight:500;color:${P.charcoal}">${esc(splitHead(doc.heads.tip).label)}</p><p style="margin:0;font-family:${SANS};font-size:24px;line-height:1.3;font-weight:500;color:${P.ink}">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<div style="padding:48px 16px 32px;text-align:center"><p style="margin:0 0 16px;font-family:${SANS};font-size:32px;line-height:1.2;font-weight:500;color:${P.ink}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:6px 14px;border:1px solid ${P.hair};border-radius:30px;font-family:${SANS};font-size:13px;line-height:1.4;font-weight:500;color:${P.mute}">${esc(t)}</span>`).join("")}</p>` : "") + `</div>`);
  return `<div style="background:${P.canvas};color:${P.charcoal};max-width:640px;margin:0 auto;font-family:${SANS};font-size:16px;line-height:1.5;${FLOW}">${out.join("")}</div>`;
}

// =====================================================================================================================
// 10. 종이 서재 (Claude 참고): 따뜻한 종이색 바탕, 명조 제목(굵지 않게), 크림색 카드와 알약, 팁은 주황 블록, 그림자 없이 색 면으로만
// =====================================================================================================================
function paper(doc: BlogDoc, c: Ctx): string {
  const P = PALETTE.paper, out: string[] = [];
  let n = 0;
  const h2 = (t: string) => `<h2 style="margin:0 0 20px;padding:0;border:0;font-family:${GARAMOND};${LNUM}font-size:36px;line-height:1.15;font-weight:500;letter-spacing:-.5px;color:${P.ink}">${esc(splitHead(t).label)}</h2>`;
  const hr = `<div style="height:1px;background:${P.hair};margin:40px 0"></div>`;
  const badge = (t: string) => `<span style="display:inline-block;margin:0 8px 8px 0;padding:4px 12px;border-radius:9999px;background:${P.card};color:${P.ink};font-family:${SANS};font-size:13px;line-height:1.4;font-weight:500">${esc(t)}</span>`;
  out.push(`<div style="margin:0 0 12px">${doc.meta.map(badge).join("")}</div>` +
    `<p style="margin:0 0 12px;font-family:${SANS};font-size:22px;line-height:1.3;font-weight:500;color:${P.ink}">${lines(doc.intro[0] ?? "")}</p>` +
    doc.intro.slice(1).map((t) => `<p style="margin:0;font-family:${SANS};font-size:14px;line-height:1.55;color:${P.muted}">${lines(t)}</p>`).join(""));
  out.push(embed(c.shortUrl, { margin: "24px 0 0", label: `margin:0 0 8px;font-family:${SANS};font-size:12px;line-height:1.4;font-weight:500;letter-spacing:1.5px;color:${P.coralDeep}`, radius: 16 }));
  if (doc.ingr.length) {
    out.push(hr + h2(doc.heads.ingr));
    out.push(`<div style="background:${P.card};border-radius:12px;padding:20px 24px">${doc.ingr.map((x, i) => `<p style="margin:0;padding:10px 0;${i ? `border-top:1px solid ${P.hairCard};` : ""}font-family:${SANS};font-size:16px;line-height:1.55;color:${P.body}"><span style="display:inline-block;width:6px;height:6px;border-radius:50%;background:${P.coral};margin-right:12px;vertical-align:2px"></span>${esc(x)}</p>`).join("")}</div>`);
  }
  out.push(hr + h2(doc.heads.steps));
  const last = doc.steps.length - 1;
  doc.steps.forEach((s, i) => {
    const photo = c.has[i] ? `<div style="margin:0 ${c.portrait ? "auto" : "0"} 16px;${c.portrait ? "width:60%;" : ""}border:1px solid ${P.hair};border-radius:16px;overflow:hidden;line-height:0;font-size:0"><img src='#${n++}' /></div>` : "";
    out.push(`<div style="margin:0 0 ${i === last ? 0 : 44}px">` +
      `<p style="margin:0 0 6px;font-family:${SANS};font-size:12px;line-height:1.4;font-weight:500;letter-spacing:1.5px;text-transform:uppercase;color:${P.coralDeep}">${esc(s.no)}</p>` +
      `<h3 style="margin:0 0 16px;padding:0;border:0;font-family:${GARAMOND};${LNUM}font-size:28px;line-height:1.2;font-weight:500;letter-spacing:-.3px;color:${P.ink}">${esc(s.label)}</h3>` +
      photo + `<p style="margin:0;font-family:${SANS};font-size:16px;line-height:1.55;color:${P.body}">${lines(s.body)}</p></div>`);
  });
  if (doc.tip) {
    out.push(hr + `<div style="background:${P.coral};color:${P.onCoral};border-radius:12px;padding:32px 24px"><p style="margin:0 0 10px;font-family:${SANS};font-size:12px;line-height:1.4;font-weight:500;letter-spacing:1.5px;text-transform:uppercase">${esc(splitHead(doc.heads.tip).label)}</p><p style="margin:0;font-family:${GARAMOND};${LNUM}font-size:26px;line-height:1.25;font-weight:600">${lines(doc.tip)}</p></div>`);
  }
  out.push(`<p style="margin:48px 0 16px;text-align:center;font-family:${GARAMOND};${LNUM}font-size:28px;line-height:1.2;font-weight:500;letter-spacing:-.3px;color:${P.ink}">${lines(doc.outro)}</p>` +
    (doc.tags ? `<p style="margin:0;text-align:center">${tagList(doc.tags).map((t) => `<span style="display:inline-block;margin:0 4px 8px;padding:4px 12px;border-radius:9999px;background:${P.card};color:${P.body};font-family:${SANS};font-size:13px;line-height:1.4;font-weight:500">${esc(t)}</span>`).join("")}</p>` : ""));
  return `<div style="background:${P.canvas};color:${P.body};max-width:640px;margin:0 auto;padding:28px 20px 28px;border-radius:12px;font-family:${SANS};font-size:16px;line-height:1.55;${FLOW}">${out.join("")}</div>`;
}

const RENDER: Record<BlogDesign, (d: BlogDoc, c: Ctx) => string> = { editorial, photocard, photofirst, calmdoc, gallery, cafemenu, colorblock, playlist, poster, paper };

/**
 * The 블로그 글 as Blogger HTML in one of the ten designs: inline styles only. <img src='#k' /> marks where the k-th attached photo goes;
 * `photo(i)` says whether step i has one. It is asked ONCE per step, in order, before anything is drawn: blogHtml()'s answer takes a photo
 * from the list each time it says yes, and the design with the big picture on top (photofirst) needs to know the last photo's number first.
 * `portrait`: the photos are taller than wide (the caller measured the first one), so the designs keep them narrower instead of full width.
 */
export function blogDesignHtml(doc: BlogDoc, design: BlogDesign, photo: (step: number) => boolean, shortUrl?: string, opts: { portrait?: boolean } = {}): string {
  const has = doc.steps.map((_, i) => !!photo(i));
  return RENDER[blogDesignOf(design)](doc, { has, portrait: !!opts.portrait, shortUrl });
}
