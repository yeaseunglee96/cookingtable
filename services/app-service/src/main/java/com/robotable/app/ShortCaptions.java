package com.robotable.app;

import java.util.List;

/**
 * 숏폼 자막의 말 (S15P31E109-534). 순수 함수만 있어서 같은 입력이면 늘 같은 줄이 나오고, 단위 시험으로 확인한다.
 * 말은 요리 이름·단계 이름·분·난이도·인분처럼 이미 있는 값으로만 만든다(칼로리·가격 같은 숫자는 만들지 않는다).
 * 한 줄은 한글 16자 이내(조사 결과: 15~20자). 사람이 쓴 이름·소개글은 그대로 두고, 그림 쪽에서 폭에 맞춰 줄바꿈한다.
 */
final class ShortCaptions {
    private ShortCaptions() {}

    static final int MAX_LINE = 16;

    /** 앱이 보내는 덧붙임 정보. 모두 비어 있어도 된다(옛 앱, 웹). */
    record Facts(String level, String serv, String date, List<Integer> at) {
        static final Facts NONE = new Facts("", "", "", List.of());

        Facts {
            level = level == null ? "" : level.strip();
            serv = serv == null ? "" : serv.strip();
            date = date == null ? "" : date.strip();
            at = at == null ? List.of() : List.copyOf(at);
        }

        /** 쉬움 · 2인분 (있는 것만), 없으면 "" */
        String detail() {
            var p = new java.util.ArrayList<String>();
            if (!level.isEmpty()) p.add(level);
            if (!serv.isEmpty()) p.add(serv + "인분");
            return String.join(" · ", p);
        }

        /** 4분 · 쉬움 · 2인분 (있는 것만) */
        String meta(int minutes) {
            String d = detail();
            return "촬영 영상 " + minutes + "분" + (d.isEmpty() ? "" : " · " + d);
        }

        /** 2026-11-09 → "11월 9일", 읽을 수 없으면 "" */
        String dateText() {
            var m = java.util.regex.Pattern.compile("^(\\d{4})-(\\d{1,2})-(\\d{1,2})").matcher(date);
            if (!m.find()) return "";
            int mo = Integer.parseInt(m.group(2)), d = Integer.parseInt(m.group(3));
            return mo < 1 || mo > 12 || d < 1 || d > 31 ? "" : mo + "월 " + d + "일";
        }

        /** 단계가 영상에서 시작하는 시각 "0:42", 없으면 "" */
        String clock(int step) {
            if (step < 0 || step >= at.size() || at.get(step) == null || at.get(step) < 0) return "";
            int s = at.get(step);
            return (s / 60) + ":" + String.format("%02d", s % 60);
        }
    }

    // ---------- 고르기 ----------
    /** 같은 씨앗(요리 이름)이면 늘 같은 말, 이웃한 단계(salt)는 다른 말이 나오게 고른다 */
    static String pick(List<String> options, String seed, int salt) {
        if (options.isEmpty()) return "";
        int h = 7;
        for (int i = 0; i < seed.length(); i++) h = h * 31 + seed.charAt(i);
        return options.get(Math.floorMod(h + salt, options.size()));
    }

    static boolean has(String label, String... words) {
        for (String w : words) if (label.contains(w)) return true;
        return false;
    }

    /** "(뒤)"처럼 앱이 붙인 꼬리와 끝 문장부호를 뗀 단계 이름 */
    static String clean(String label) {
        String s = label == null ? "" : label.replaceAll("\\s*\\(뒤\\)$", "").strip();
        return s.replaceAll("[.!?~…]+$", "").strip();
    }

    // ---------- A. 예능 자막 (speed) ----------
    static final List<String> A_OPEN = List.of("요리 과정을 볼까요?", "단계별로 살펴봐요", "오늘의 요리 기록");
    static final List<String> A_FRY = List.of("볶는 과정을 담았어요", "볶기 단계예요", "영상 속 볶는 장면");
    static final List<String> A_ADD = List.of("재료를 더하는 장면", "넣는 순서를 살펴봐요", "다음 재료를 넣어요");
    static final List<String> A_BOIL = List.of("익히는 과정을 살펴봐요", "영상 속 조리 과정", "다음 단계도 볼까요?");
    static final List<String> A_CUT = List.of("손질 과정을 담았어요", "써는 장면을 살펴봐요", "손질 단계예요");
    static final List<String> A_PLATE = List.of("담는 과정을 담았어요", "마무리 장면이에요", "그릇에 담는 단계");
    static final List<String> A_ANY = List.of("이 단계를 살펴봐요", "과정을 영상으로 남겨요", "다음 장면도 볼까요?");
    static final List<String> A_END = List.of("요리 기록을 남겨요", "단계별로 다시 볼까요?", "기록을 저장해 두세요");

    static String speedReaction(String label, String seed, int i) {
        String l = clean(label);
        if (has(l, "볶", "굽", "지지", "튀")) return pick(A_FRY, seed, i);
        if (has(l, "끓", "삶", "졸", "데치")) return pick(A_BOIL, seed, i);
        if (has(l, "썰", "손질", "다지", "자르")) return pick(A_CUT, seed, i);
        if (has(l, "담", "올리", "완성", "플레이팅")) return pick(A_PLATE, seed, i);
        if (has(l, "넣", "투하", "섞", "붓", "뿌리")) return pick(A_ADD, seed, i);
        return pick(A_ANY, seed, i);
    }

    // ---------- B. 감성 브이로그 (vlog) ----------
    static final List<String> B_LEAD = List.of("요리 과정을 담아요", "오늘의 요리 기록", "한 장면씩 살펴봐요");
    static final List<String> B_QUIET = List.of("영상을 따라 살펴봐요", "과정을 기록해 두어요", "단계별로 담아 두어요", "다음 장면을 볼까요", "이 장면도 남겨 두어요", "요리 기록을 함께 봐요");

    // ---------- D. 밈·유머 (meme) ----------
    /** -950: about what one step slot (2~2.5 s, a little faster when needed) can say */
    static final int STEP_SYLLABLES = 20;
    static final List<String> D_STICKER = List.of("오늘의 요리 기록", "단계별 요리 이야기", "영상으로 담은 요리");
    static final List<String> D_PUNCH = List.of("여기서 다음 단계로", "이 장면을 살펴봐요", "과정도 기록해 두기", "다음 장면도 볼까요", "요리 기록은 계속", "단계별로 다시 보기");
    static final List<String> D_MEAT = List.of("고기 요리 과정", "고기를 넣는 장면", "고기 요리 기록");
    static final List<String> D_RICE = List.of("밥 요리 과정", "밥이 들어가는 단계", "밥 요리 기록");
    static final List<String> D_END = List.of("기록을 남겨요", "과정을 정리했어요", "단계별로 담았어요");
    static final List<String> D_TAIL = List.of("다음 요리도 기록하기", "기록을 저장해 두세요", "다음 장면도 기대해요");

    static String memePunch(String label, String seed, int i) {
        String l = clean(label);
        if (has(l, "소고기", "고기", "불고기", "삼겹", "스테이크", "닭")) return pick(D_MEAT, seed, i);
        if (has(l, "밥", "볶음밥", "덮밥")) return pick(D_RICE, seed, i);
        return pick(D_PUNCH, seed, i);
    }

    // ---------- 이모지 ----------
    /** 단계 이름에 어울리는 이모지(그림이 있는 것만): 고기 🥩, 밥 🍚, 면 🍜, 양파 🧅, 마늘 🧄, 칼질 🔪, 기름·팬 🍳, 볶기 🔥 */
    static String stepEmoji(String label, int i) {
        String l = clean(label);
        if (has(l, "소고기", "불고기", "고기", "스테이크", "닭", "삼겹", "베이컨")) return "🥩";
        if (has(l, "밥", "죽", "덮밥", "필라프", "리조또")) return "🍚";
        if (has(l, "국수", "파스타", "우동", "라면", "면")) return "🍜";
        if (has(l, "양파")) return "🧅";
        if (has(l, "마늘")) return "🧄";
        if (has(l, "썰", "손질", "다지")) return "🔪";
        if (has(l, "기름", "두르", "달구", "예열", "팬")) return "🍳";
        if (has(l, "볶", "굽", "지지", "튀")) return "🔥";
        return List.of("🔥", "😋", "👍", "🍳").get(Math.floorMod(i, 4));
    }

    // ---------- C·E. 한 줄 팁 (앱 domain.ts 의 TIPS 와 같은 문장) ----------
    private static final String[][] TIPS = {
        {"예열", "팬이 충분히 달궈질 때까지 기다려 주세요"},
        {"데우", "기름이 살짝 일렁이면 준비 끝이에요"},
        {"볶", "타지 않게 주걱으로 골고루 저어 주세요", "센 불에서 재료가 겹치지 않게 펼쳐 볶아 주세요", "재료 색이 바뀌고 숨이 죽을 때까지 볶아 주세요"},
        {"끓", "중간중간 저어 바닥에 눌어붙지 않게 해 주세요", "보글보글 끓어오르면 불을 중불로 줄여 주세요"},
        {"넣", "한꺼번에 넣고 바로 섞어 주세요", "넣은 뒤 재료가 고루 퍼지게 펼쳐 주세요"},
        {"뿌리", "골고루 뿌려 마무리해 주세요"},
        {"끄", "남은 열로 한 번 더 섞어 주세요"},
        {"담", "따뜻할 때 바로 담아 주세요"},
        {"삶", "물이 끓어오른 뒤 넣어 주세요"},
        {"굽", "한쪽이 노릇해지면 뒤집어 주세요"},
        {"썰", "비슷한 크기로 썰면 고르게 익어요"},
        {"졸이", "약불로 줄이고 농도를 보며 졸여 주세요"},
        {"익히", "속까지 익었는지 한 번 확인해 주세요"},
        {"두르", "팬 전체에 고루 퍼지게 둘러 주세요"},
        {"재우", "양념이 고루 배게 버무려 두세요"},
    };

    /** 단계 이름에 맞는 한 줄 팁, 맞는 것이 없으면 "". 같은 동작이 여러 번 나오면 돌아가며 다른 문장. */
    static String tip(String label, int i, List<String> labels) {
        String l = norm(label);
        for (String[] t : TIPS) {
            if (!l.contains(t[0])) continue;
            int used = 0;
            for (int k = 0; k < i && k < labels.size(); k++) if (norm(labels.get(k)).contains(t[0])) used++;
            return t[1 + used % (t.length - 1)];
        }
        return "";
    }

    /** "투하·붓기"도 "넣기"로 읽어 같은 팁을 찾는다 */
    private static String norm(String label) { return clean(label).replace("투하", "넣").replace("붓", "넣"); }

    // =========================================================================================================
    // 음성 멘트 (S15P31E109-534): 자막과 같은 내용을 말로, 칸(첫 장면·단계·마무리)마다 한 문장.
    // 말투는 스타일을 따른다: 예능·밈은 감탄사와 의성어로 신나게, 브이로그·스토리는 차분하게, 레시피·깔끔은 또렷하게.
    // 요리 이름·단계 이름·분·단계 수 말고는 지어내지 않는다. "~" 는 읽는 방식이 정해지지 않아 말에는 쓰지 않는다.
    // =========================================================================================================
    static final List<String> A_LEAD = List.of("자 이제", "다음은", "이어서", "오오,", "좋아요,", "그리고");

    /** 단계 동작에 어울리는 의성어·의태어 (없으면 "") */
    static String sound(String label) {
        String l = clean(label);
        if (has(l, "볶", "굽", "지지", "튀")) return "치익!";
        if (has(l, "끓", "삶", "졸", "데치")) return "보글보글!";
        if (has(l, "썰", "다지", "손질")) return "쓱쓱!";
        if (has(l, "두르")) return "쪼르르!";
        if (has(l, "섞", "젓")) return "슥슥!";
        if (has(l, "투하", "넣", "붓", "뿌리")) return "퐁당!";
        if (has(l, "예열", "달구")) return "후끈!";
        if (has(l, "담", "올리")) return "짠!";
        return "";
    }

    private static boolean hangul(char c) { return c >= 0xAC00 && c <= 0xD7A3; }
    private static boolean batchim(char c) { return hangul(c) && (c - 0xAC00) % 28 != 0; }
    /** 을/를 */
    static String eul(String w) { return w.isEmpty() ? w : w + (batchim(w.charAt(w.length() - 1)) ? "을" : "를"); }

    private static final String[][] POLITE = {
        {"넣기", "넣어요"}, {"볶기", "볶아요"}, {"끓이기", "끓여요"}, {"썰기", "썰어요"}, {"섞기", "섞어요"}, {"담기", "담아요"}, {"굽기", "구워요"},
        {"삶기", "삶아요"}, {"뒤집기", "뒤집어요"}, {"젓기", "저어요"}, {"졸이기", "졸여요"}, {"익히기", "익혀요"}, {"뿌리기", "뿌려요"}, {"올리기", "올려요"},
        {"두르기", "둘러요"}, {"끄기", "꺼요"}, {"켜기", "켜요"}, {"식히기", "식혀요"}, {"예열하기", "예열해요"}, {"데우기", "데워요"}, {"재우기", "재워요"}, {"하기", "해요"}};

    /** "양파 볶기" → "양파를 볶아요." (앱 domain.ts 의 sentence 와 같은 규칙, 해요체). 모르는 끝말은 그대로 "양념 소고기 투하." */
    static String polite(String label) {
        String c = clean(label).replaceAll("([가-힣])기·", "$1고 ");
        for (String[] v : POLITE) {
            if (!c.endsWith(v[0])) continue;
            String head = c.substring(0, c.length() - v[0].length()).strip();
            if (v[0].equals("하기") && head.isEmpty()) return c + ".";
            if (!head.isEmpty() && !v[0].equals("하기")) {
                char last = head.charAt(head.length() - 1);
                if (hangul(last) && !head.matches(".*([고서며에로도과와을를]|에서)$")) head += batchim(last) ? "을" : "를";
            }
            return (head + (head.endsWith("·") ? "" : " ") + v[1] + ".").strip();
        }
        return c + ".";
    }

    /** 말할 글자(한글·글자·숫자) 수: 칸 길이에 들어가는지 어림하는 데 쓴다 */
    static int syllables(String s) {
        int n = 0;
        for (char c : s.toCharArray()) if (Character.isLetterOrDigit(c)) n++;
        return n;
    }

    private static String end(String s) { return s.replaceAll("[.!?~…\s]+$", "").strip(); }

    /** 칸 수 n + 2 개의 문장: [첫 장면, 단계 1..n, 마무리]. note 는 사람이 쓴 한 줄 소개(없으면 ""). */
    static List<String> spoken(String look, String dish, int minutes, List<String> labels, String note, String cta, Facts f) {
        int n = labels.size();
        String d = dish.strip(), nt = note == null ? "" : note.strip(), c = cta == null ? "" : end(cta.strip());
        List<String> out = new java.util.ArrayList<>();
        switch (look) {
            case "vlog" -> {
                out.add(nt.isEmpty() ? "오늘은 " + eul(d) + " 만들어요." : nt);
                for (int i = 0; i < n; i++) out.add(polite(labels.get(i)));
                out.add("오늘의 요리 기록입니다.");
            }
            case "info" -> {
                out.add(nt.isEmpty() ? d + " 레시피, " + n + "단계로 알려드릴게요." : nt);
                for (int i = 0; i < n; i++) out.add((i + 1) + "단계, " + clean(labels.get(i)) + ".");
                out.add("완성이에요! 레시피 저장해 두세요.");
            }
            case "meme" -> {
                // S15P31E109-950 (QA 11/19: "단계에 대한 내용을 중심으로 말해야 한다"): a long step name used to be dropped for a filler line
                // ("이 장면을 살펴봐요"). Now every step says its number and name; the step's own tip follows only when it still fits the slot.
                out.add(nt.isEmpty() ? "오늘은 " + d + ", " + n + "단계로 만들어요!" : nt);
                for (int i = 0; i < n; i++) {
                    String l = clean(labels.get(i)), line = (i + 1) + "단계, " + l + "!", t = tip(labels.get(i), i, labels);
                    out.add(!t.isEmpty() && syllables(line + t) <= STEP_SYLLABLES ? line + " " + t + "." : line);
                }
                out.add("완성! " + d + " 맛있게 드세요!");
            }
            case "diet" -> {
                out.add(nt.isEmpty() ? "촬영 영상 " + minutes + "분, " + d + ", " + n + "단계로 정리했어요." : nt);
                for (int i = 0; i < n; i++) out.add(clean(labels.get(i)) + ".");
                out.add("완성이에요. " + (c.isEmpty() ? "맛있게 드세요." : c + "."));
            }
            case "story" -> {
                out.add(nt.isEmpty() ? "그날의 기록, " + d + "." : nt);
                for (int i = 0; i < n; i++) out.add(polite(labels.get(i)));
                out.add(d + ". " + (c.isEmpty() ? "다음 편에서 계속." : c + "."));
            }
            default -> {   // speed: 예능
                out.add(nt.isEmpty() ? d + ", 촬영 영상 " + minutes + "분. " + pick(A_OPEN, d, 0) : nt);
                for (int i = 0; i < n; i++) {
                    String l = clean(labels.get(i)), snd = sound(l);
                    out.add((!snd.isEmpty() && i % 2 == 0 ? snd : pick(A_LEAD, d, i)) + " " + l + "!");
                }
                out.add("완성! " + pick(A_END, d, 0));
            }
        }
        return out;
    }
}
