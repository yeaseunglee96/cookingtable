"""Write report/method_catalog.csv: readable names and families for every s1bench method id.

Names follow "<features> · <segmenter> (variant)". Method ids in results stay unchanged;
reports map ids to names through this file.

    python tools/write_method_catalog.py
"""
from __future__ import annotations

import csv
import glob
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]

G, C, S, P, B = ("Gemma embedding", "CLIP embedding", "Colour/texture statistics", "Pixel motion",
                 "Baseline/control")
OPT, PEN, TREE, CLU, LOC, PEAK, GRAPH = (
    "Optimal segmentation", "Penalized segmentation", "Greedy split tree", "Clustering",
    "Local change score + peaks", "Signal peaks", "Graph change points")
ARC, KIT, VT, E109, NEW = ("S1 archive", "portable-transition-tests kit", "robotable_videotree",
                           "장효준 weekend run.py", "new in s1bench")
GIN = "1 fps, full frame, native res, FP32, 280 tokens"
CIN = "1 fps, cooking-area crop"
EIN = "2 fps, 320 px"
BUD = "2/4/8 per min"

ROWS = [
    # method_id, name, features, segmenter, input, budget, source, note
    ("uniform", "Uniform spacing", B, "Evenly spaced", "-", BUD, ARC, "Coverage baseline; uses no video content"),
    ("ptt_dense", "Every second", B, "Every sample", "1 fps", "dense", KIT, "Recall upper bound; every interior second"),
    ("egemma_kts_1fps", "Gemma · KTS", G, OPT, GIN, BUD, NEW, "Kernel temporal segmentation, exactly k cuts, min 3 s"),
    ("ptt_l2_pelt_budget", "Gemma · PELT (L2)", G, OPT, GIN, BUD, NEW, "Kit PELT solver; penalty searched to hit k; min 2 s"),
    ("ptt_rbf_pelt_budget", "Gemma · PELT (RBF)", G, OPT, GIN, BUD, NEW, "RBF-kernel cost, gamma 0.5; penalty searched to hit k"),
    ("ptt_l2_tree", "Gemma · split tree (L2)", G, TREE, GIN, BUD, KIT, "Best-first binary splits by L2 cost reduction"),
    ("ptt_rbf_tree", "Gemma · split tree (RBF)", G, TREE, GIN, BUD, KIT, "Best-first binary splits by RBF cost reduction"),
    ("ptt_kmeans_tree", "Gemma · split tree (K-means)", G, TREE, GIN, BUD, KIT, "2-means per node, projected to a time cut"),
    ("egemma_local_similarity_1fps", "Gemma · local similarity", G, LOC, GIN, BUD, NEW,
     "Within-side vs cross-side similarity, 3 s + 8 s windows"),
    ("egemma_window_change_1fps", "Gemma · window change", G, LOC, GIN, BUD, VT, "Cosine distance of 3 s before/after means"),
    ("ptt_visual_peaks", "Gemma · change peaks", G, LOC, GIN, BUD, KIT, "Adjacent L2 split gain, ranked peaks"),
    ("egemma_tree_1fps", "Gemma · VideoTree", G, CLU, GIN, BUD, VT,
     "Hierarchical K-means leaves; leaf changes; timestamps at sample midpoints"),
    ("egemma_grouping_1fps", "Gemma · K-means grouping", G, CLU, GIN, BUD + " (cap)", VT, "4 flat clusters; returns fewer than k"),
    ("ptt_flat_kmeans_ranked", "Gemma · K-means switches", G, CLU, GIN, BUD, KIT, "k+1 clusters, switches ranked by split gain"),
    ("ptt_twfinch", "Gemma · TW-FINCH", G, CLU, GIN, BUD + " (target)", KIT, "Author code; k+1 cluster target; can exceed k"),
    ("ptt_rbf_pelt", "Gemma · PELT (RBF, kit penalty)", G, PEN, GIN, "kit preset", KIT, "Penalty 0.75, tuned on the kit cooking video"),
    ("ptt_l2_pelt", "Gemma · PELT (L2, kit penalty)", G, PEN, GIN, "kit preset", KIT, "Penalty 0.35"),
    ("ptt_binary_seg", "Gemma · binary segmentation (kit penalty)", G, PEN, GIN, "kit preset", KIT, "Penalty 0.35"),
    ("ptt_bottomup_seg", "Gemma · bottom-up segmentation (kit penalty)", G, PEN, GIN, "kit preset", KIT, "Penalty 0.35"),
    ("ptt_graph", "Gemma · graph change points (kit penalty)", G, GRAPH, GIN, "kit preset", KIT,
     "g.SBS + ep-BIC adaptation, k-MST, 999 permutations"),
    ("ptt_kmeans", "Gemma · K-means (k=16)", G, CLU, GIN, "kit preset", KIT, "Fixed k regardless of video length"),
    ("ptt_time_kmeans", "Gemma · time-weighted K-means (k=24)", G, CLU, GIN, "kit preset", KIT, "Time feature weight 2"),
    ("ptt_rtp", "Gemma · RTP parsing (kit threshold)", G, LOC, GIN, "kit preset", KIT, "Recursive checkerboard-novelty splits"),
    ("ptt_sliding_window", "Gemma · sliding window (kit threshold)", G, LOC, GIN, "kit preset", KIT, "Radius 5, gain threshold 0.5"),
    ("clip_kts_1fps", "CLIP · KTS", C, OPT, CIN, BUD, ARC, "ViT-B/32; archive CLIP+KTS"),
    ("clip_pelt_budget", "CLIP · PELT (L2)", C, OPT, CIN, BUD, ARC, "Archive reproduce_pelt.py rule; min 3 s"),
    ("clip_rbf_pelt_budget", "CLIP · PELT (RBF)", C, OPT, CIN, BUD, NEW, "RBF cost on CLIP features"),
    ("clip_local_similarity_1fps", "CLIP · local similarity", C, LOC, CIN, BUD, ARC, "UBoCo/DDM-inspired proxy, 3 s + 8 s"),
    ("e109_pmsc_full_w5", "PMSC · 5 s", S, LOC, EIN + ", full frame", BUD, E109,
     "Mean + variance shift of Lab/LBP/edge/motion statistics, smoothed"),
    ("e109_pmsc_full_w3", "PMSC · 3 s", S, LOC, EIN + ", full frame", BUD, E109, ""),
    ("e109_pmsc_full_w8", "PMSC · 8 s", S, LOC, EIN + ", full frame", BUD, E109, ""),
    ("e109_pmsc_full_no_persistence", "PMSC · 5 s, no smoothing", S, LOC, EIN + ", full frame", BUD, E109, "Persistence smoothing off"),
    ("e109_pmsc_color_w5", "PMSC · colour only, 5 s", S, LOC, EIN + ", full frame", BUD, E109, "Lab statistics only"),
    ("e109_lab_tw5", "Lab colour · 5 s window change", S, LOC, EIN + ", full frame", BUD, E109, ""),
    ("e109_lab_center_tw5", "Lab colour · 5 s window change (centre)", S, LOC, EIN + ", centre ellipse", BUD, E109,
     "Identical computation to e109_feature_color"),
    ("e109_feature_color", "Centre colour · 5 s window change", S, LOC, EIN + ", centre ellipse", BUD, E109,
     "Identical computation to e109_lab_center_tw5"),
    ("e109_feature_texture", "Centre texture (LBP) · 5 s window change", S, LOC, EIN + ", centre ellipse", BUD, E109, ""),
    ("e109_feature_shape", "Centre edges · 5 s window change", S, LOC, EIN + ", centre ellipse", BUD, E109, ""),
    ("e109_feature_fusion", "Centre features · rank fusion", S, LOC, EIN + ", centre ellipse", BUD, E109,
     "Mean rank of colour, texture, edges and motion"),
    ("e109_hsv_tw5", "HSV histogram · 5 s window change", S, LOC, EIN + ", full frame", BUD, E109, "Bhattacharyya distance of window means"),
    ("e109_hsv_full", "HSV histogram · adjacent change", S, PEAK, EIN + ", full frame", BUD, E109, ""),
    ("e109_hsv_center_proxy", "HSV histogram · adjacent change (centre)", S, PEAK, EIN + ", centre ellipse", BUD, E109, ""),
    ("e109_abd_style_lab", "Lab colour · ABD-style adjacent change", S, PEAK, EIN + ", full frame", BUD, E109, "5 s smoothed, adjacent cosine"),
    ("e109_foote_style_lab", "Lab colour · Foote-style 5 s contrast", S, LOC, EIN + ", full frame", BUD, E109, ""),
    ("e109_pelt_lab_fixed_grid", "Lab colour · PELT (penalty grid)", S, PEN, EIN + ", full frame", BUD + " (cap)", E109,
     "Union of 4 fixed penalties; returns fewer than k"),
    ("frame_difference_4fps", "Frame diff · 4 fps", P, PEAK, "4 fps, cooking-area crop", BUD, ARC, "Top-4 tile change + onset score"),
    ("frame_difference_1fps", "Frame diff · 1 fps", P, PEAK, "1 fps, cooking-area crop", BUD, ARC, ""),
    ("frame_difference_4fps_160", "Frame diff · 4 fps, 160 px", P, PEAK, "4 fps, crop resized 160x160", BUD, ARC, "FlowGEBD-matched input"),
    ("frame_difference_6fps_160", "Frame diff · 6 fps, 160 px", P, PEAK, "6 fps, crop resized 160x160", BUD, ARC, ""),
    ("frame_difference_4fps_refined", "Frame diff · 4 fps + refine", P, PEAK, "4 fps + native-fps windows", BUD, ARC,
     "Timestamps refined on native frames"),
    ("multiscale_hybrid_4fps", "Frame diff + colour shift · hybrid", P, PEAK, "4 fps, cooking-area crop", BUD, ARC, "3:1 fast/slow candidate quota"),
    ("optical_flow_4fps", "Optical flow · 4 fps", P, PEAK, "4 fps, cooking-area crop", BUD, ARC, "Farneback top-tile magnitude"),
    ("e109_gray_adjacent", "Gray · adjacent change (2 fps)", P, PEAK, EIN + ", full frame", BUD, E109, ""),
    ("e109_feature_motion", "Centre motion · 5 s window change", P, LOC, EIN + ", centre ellipse", BUD, E109, ""),
    ("e109_entry_proxy", "Centre motion · burst", P, PEAK, EIN + ", centre ellipse", BUD, E109, "Max-filtered centre motion (entry proxy)"),
    ("e109_entry_x_persistence", "Centre motion burst × state change", P, PEAK, EIN + ", centre ellipse", BUD, E109, ""),
    ("flowgebd_fn", "FlowGEBD · flow magnitude", P, PEAK, "4 fps, crop 160x160, 41 patches", BUD + " + raw", ARC,
     "Paper-near independent implementation"),
    ("flowgebd_pt", "FlowGEBD · point-track loss", P, PEAK, "4 fps, crop 160x160, 41 patches", BUD + " + raw", ARC, ""),
    ("flowgebd_ensemble", "FlowGEBD · combined", P, PEAK, "4 fps, crop 160x160, 41 patches", BUD + " + raw", ARC, ""),
]


FAMILY_ORDER = [B, P, S, C, G]

# Korean text for the dictionary and the *_ko catalog columns. Method names and ids stay English.
KO = {
    B: "기준선·대조군", P: "픽셀 움직임", S: "색·질감 통계", C: "CLIP 임베딩", G: "Gemma 임베딩",
    OPT: "최적 분할", PEN: "벌점 기반 분할(고정 설정)", TREE: "탐욕적 분할 트리", CLU: "군집화",
    LOC: "국소 변화 점수 + 피크 선택", PEAK: "신호 피크 선택", GRAPH: "그래프 변화점",
    "Evenly spaced": "균일 간격", "Every sample": "모든 샘플",
    ARC: "S1 아카이브", KIT: "portable-transition-tests 키트", VT: "robotable_videotree",
    E109: "장효준 주말 run.py", NEW: "s1bench 신규",
}
FAMILY_TEXT_KO = {
    B: "영상 내용을 쓰지 않는 균일 간격과, 샘플링한 모든 초를 후보로 내는 대조군이다. 다른 방법을 비교하는 눈금 역할을 한다.",
    P: "픽셀 수준의 변화를 본다. 프레임 차분, 광류, 움직임 급증이 여기에 속한다.",
    S: "직접 설계한 색·질감·에지 통계를 쓴다. 장효준 주말 벤치마크(run.py)의 순위 방법이며 2fps로 계산한다.",
    C: "조리 영역 crop을 CLIP ViT-B/32로 임베딩해 쓴다. 1fps.",
    G: "EmbeddingGemma-2 이미지 임베딩(이미지 토큰 상한 280)을 쓴다. 원본 해상도 전체 프레임, 1fps, FP32.",
}
INPUT_KO = [
    ("1 fps, full frame, native res, FP32, 280 tokens", "1fps, 전체 프레임, 원본 해상도, FP32, 토큰 280"),
    ("1 fps, cooking-area crop", "1fps, 조리 영역 crop"), ("4 fps, cooking-area crop", "4fps, 조리 영역 crop"),
    ("4 fps, crop resized 160x160", "4fps, crop 160×160 축소"), ("6 fps, crop resized 160x160", "6fps, crop 160×160 축소"),
    ("4 fps + native-fps windows", "4fps + 원본 fps 국소 구간"), ("4 fps, crop 160x160, 41 patches", "4fps, crop 160×160, 패치 41개"),
    ("2 fps, 320 px, full frame", "2fps, 320px, 전체 프레임"), ("2 fps, 320 px, centre ellipse", "2fps, 320px, 중앙 타원"),
    ("1 fps", "1fps"),
]
BUDGET_KO = [("2/4/8 per min", "분당 2/4/8개"), (" (cap)", " (상한)"), (" (target)", " (목표)"), (" + raw", " + 원본 후보"),
             ("kit preset", "키트 고정값"), ("dense", "전체")]
NOTE_KO = {
    "uniform": "내용 기준선. 영상 내용을 쓰지 않는다",
    "ptt_dense": "재현율 상한. 내부의 모든 초",
    "egemma_kts_1fps": "커널 시간 분할, 정확히 k개 절단, 최소 3초",
    "ptt_l2_pelt_budget": "키트 PELT 풀이기, k에 맞도록 벌점 탐색, 최소 2초",
    "ptt_rbf_pelt_budget": "RBF 커널 비용(gamma 0.5), k에 맞도록 벌점 탐색",
    "ptt_l2_tree": "L2 비용 감소가 가장 큰 구간부터 이분할",
    "ptt_rbf_tree": "RBF 비용 감소가 가장 큰 구간부터 이분할",
    "ptt_kmeans_tree": "노드마다 2-means 후 시간 절단으로 투영",
    "egemma_local_similarity_1fps": "같은 쪽 유사도 − 건너편 유사도, 3초·8초 창",
    "egemma_window_change_1fps": "앞뒤 3초 평균의 코사인 거리",
    "ptt_visual_peaks": "인접 L2 분할 이득의 피크 순위",
    "egemma_tree_1fps": "계층 K-means 잎이 바뀌는 지점, 샘플 중간점 시각",
    "egemma_grouping_1fps": "평면 군집 4개, k보다 적게 반환",
    "ptt_flat_kmeans_ranked": "군집 k+1개, 전환 지점을 분할 이득으로 순위화",
    "ptt_twfinch": "저자 코드, 목표 군집 k+1개, k를 넘을 수 있음",
    "ptt_rbf_pelt": "벌점 0.75 (키트의 조리 영상 1편에 맞춘 값)",
    "ptt_l2_pelt": "벌점 0.35", "ptt_binary_seg": "벌점 0.35", "ptt_bottomup_seg": "벌점 0.35",
    "ptt_graph": "g.SBS + ep-BIC 적용판, k-MST, 순열 999회",
    "ptt_kmeans": "영상 길이와 관계없는 고정 k",
    "ptt_time_kmeans": "시간 특징 가중치 2",
    "ptt_rtp": "체커보드 신규성 피크에서 재귀 분할",
    "ptt_sliding_window": "반경 5, 이득 임계값 0.5",
    "clip_kts_1fps": "ViT-B/32, 아카이브 CLIP+KTS",
    "clip_pelt_budget": "아카이브 reproduce_pelt.py 규칙, 최소 3초",
    "clip_rbf_pelt_budget": "CLIP 특징의 RBF 비용",
    "clip_local_similarity_1fps": "UBoCo/DDM 착안 대리 방법, 3초·8초",
    "e109_pmsc_full_w5": "Lab·LBP·에지·움직임 통계의 평균·분산 변화, 평활",
    "e109_pmsc_full_no_persistence": "지속성 평활 끔",
    "e109_pmsc_color_w5": "Lab 통계만 사용",
    "e109_lab_center_tw5": "e109_feature_color와 같은 계산",
    "e109_feature_color": "e109_lab_center_tw5와 같은 계산",
    "e109_feature_fusion": "색·질감·에지·움직임 순위 평균",
    "e109_hsv_tw5": "창 평균의 Bhattacharyya 거리",
    "e109_abd_style_lab": "5초 평활, 인접 코사인",
    "e109_pelt_lab_fixed_grid": "고정 벌점 4개의 합집합, k보다 적게 반환",
    "frame_difference_4fps": "상위 4개 타일 변화 + onset 점수",
    "frame_difference_4fps_160": "FlowGEBD와 같은 입력",
    "frame_difference_4fps_refined": "원본 프레임에서 시각 보정",
    "multiscale_hybrid_4fps": "빠른 변화:느린 변화 후보 3:1 할당",
    "optical_flow_4fps": "Farneback 광류 상위 타일 크기",
    "e109_entry_proxy": "최대값 필터를 거친 중앙 움직임(재료 투입 대리 지표)",
    "flowgebd_fn": "논문 근접 독립 구현",
}
GLOSSARY_KO = [
    ("Gemma", "EmbeddingGemma-2 프레임 임베딩(768차원, 이미지 토큰 280)"),
    ("CLIP", "OpenAI CLIP ViT-B/32 이미지 임베딩"),
    ("KTS", "Kernel Temporal Segmentation. 각 구간 안의 프레임이 서로 비슷하도록 정확히 k개 절단을 동적 계획법으로 찾는다"),
    ("PELT", "Pruned Exact Linear Time 변화점 탐색. 벌점이 절단 개수를 정한다. 예산형은 영상마다 k개가 나오도록 벌점을 탐색한다"),
    ("L2 / RBF", "구간 비용. 단순 제곱 거리(L2) 또는 가우시안 커널(RBF, gamma 계수 0.5)"),
    ("split tree(분할 트리)", "비용 감소가 가장 큰 시간 구간부터 둘로 나누는 탐욕적 분할(키트의 temporal tree)"),
    ("local similarity(국소 유사도)", "한 지점의 같은 쪽 유사도에서 건너편 유사도를 뺀 값(UBoCo/DDM 착안), 3초·8초 창"),
    ("window change(창 변화)", "각 지점 바로 앞뒤 창의 평균 사이 거리"),
    ("VideoTree", "robotable_videotree 계층 K-means. 잎 군집이 바뀌는 지점을 절단으로 쓴다"),
    ("TW-FINCH", "시간 가중 FINCH 군집화(저자 코드)"),
    ("RTP", "유사도 행렬의 체커보드 신규성 피크에서 재귀적으로 나누는 방식"),
    ("PMSC", "Persistent multivariate state change. 색·질감·에지·움직임 통계의 평균·분산 변화를 평활해 쓴다"),
    ("LBP", "Local binary pattern 질감 히스토그램"),
    ("ABD / Foote", "ABD와 Foote 신규성 논문에서 가져온 인접 변화·체커보드 대비 점수(적용판)"),
    ("FlowGEBD", "WACV 2024 광류 기반 경계 검출기의 논문 근접 독립 구현"),
    ("centre(중앙)", "화면 중앙 타원 영역. 팬을 대신하는 고정 영역이며 추적하지 않는다"),
    ("kit penalty / threshold / k=", "portable-transition-tests 키트의 고정 설정. 키트의 조리 영상 1편에 맞춘 값이며 예산을 맞추지 않는다"),
    ("(cap) / (target)", "예산형이지만 k보다 적게(cap) 또는 조금 많게(target) 낼 수 있는 방법"),
]


def ko(value: str, table=None) -> str:
    if table is None:
        return KO.get(value, value)
    for en, k in table:
        value = value.replace(en, k)
    return value


def ko_columns(r) -> list:
    return [ko(r[2]), ko(r[3]), ko(r[4], INPUT_KO), ko(r[5], BUDGET_KO), ko(r[6]), NOTE_KO.get(r[0], r[7])]


def write_markdown(rows, path: Path = HERE / "report" / "METHOD_NAMES.md") -> None:
    lines = [
        "# S1 방법 이름 사전", "",
        "s1bench의 모든 방법 ID에 읽기 쉬운 이름을 붙였다. 결과 파일, 캐시, 코드는 원래 ID를 그대로 쓰고 "
        "보고서와 그림에는 아래 이름을 쓴다. 기계 판독용 목록은 같은 폴더의 `method_catalog.csv`다. "
        "두 파일은 Robotable `s1_methods/tools/write_method_catalog.py`로 함께 생성한다.", "",
        "## 이름 규칙", "",
        "`<특징> · <후보 선택 방식> (변형)`", "",
        "- **특징**: 각 프레임을 무엇으로 바꾸는가(Gemma, CLIP, PMSC, Lab colour, HSV histogram, "
        "Frame diff, Optical flow 등).",
        "- **후보 선택 방식**: 그 특징에서 후보 시각을 어떻게 고르는가(KTS, PELT, split tree, "
        "local similarity, peaks 등).",
        "- **변형**: 같은 계열의 방법을 구분하는 데 필요한 것만 적는다(비용 함수, 창 길이, 프레임 속도, 고정 설정).", "",
        "예산: 따로 표시하지 않으면 모든 방법은 분당 2·4·8개 예산에서 "
        "k = round(분당 개수 × 영상 길이(초) / 60)개 안팎의 후보를 낸다.", "",
        "## 용어", "",
        "| 용어 | 뜻 |", "|---|---|",
        *[f"| {t} | {m} |" for t, m in GLOSSARY_KO], "",
        f"## 특징 계열별 이름 ({len(rows)}개)", "",
    ]
    for fam in FAMILY_ORDER:
        group = [r for r in rows if r[2] == fam]
        lines += [f"### {KO[fam]} ({len(group)}개)", "", FAMILY_TEXT_KO[fam], "",
                  "| 새 이름 | 기존 ID | 후보 선택 방식 | 입력 | 예산 | 출처 | 메모 |",
                  "|---|---|---|---|---|---|---|"]
        for r in group:
            _, seg, inp, bud, src, note = ko_columns(r)
            lines.append(f"| {r[1]} | `{r[0]}` | {seg} | {inp} | {bud} | {src} | {note} |")
        lines.append("")
    lines += ["## 기존 ID → 새 이름 (알파벳순)", "", "| 기존 ID | 새 이름 |", "|---|---|"]
    lines += [f"| `{r[0]}` | {r[1]} |" for r in sorted(rows, key=lambda r: r[0])]
    lines += ["", "## 참고", "",
              "- `e109_lab_center_tw5`와 `e109_feature_color`는 같은 계산(중앙 타원 Lab 통계 15개의 5초 창 변화)이다. "
              "후보가 항상 같으므로 비교할 때는 하나만 쓴다.",
              "- ID 접두어: `egemma_`·`ptt_`는 Gemma 특징, `clip_`은 CLIP 특징을 쓴다. `e109_`는 장효준 run.py의 "
              "순위 결과를 s1bench 예산으로 가져온 것이다. 나머지는 S1 아카이브 방법이다.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def load(path: Path = HERE / "report" / "method_catalog.csv") -> dict:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return {r["method_id"]: r for r in csv.DictReader(f)}


def main():
    names = [r[1] for r in ROWS]
    assert len(set(names)) == len(names), "duplicate display names"
    ids = {m for f in glob.glob(str(HERE / "results/unified/candidates/*.json"))
           for m in json.loads(Path(f).read_text(encoding="utf-8"))["methods"]}
    mine = {r[0] for r in ROWS}
    print("in results, not catalogued:", sorted(ids - mine))
    print("catalogued, not in results:", sorted(mine - ids))
    untranslated = sorted({x for r in ROWS for x in (ko(r[4], INPUT_KO), ko(r[5], BUDGET_KO))
                           if any(w in x for w in (" fps", "per min", "resized", "preset", "full frame", "cooking-area", "centre"))})
    print("untranslated input/budget strings:", untranslated)
    out = HERE / "report" / "method_catalog.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method_id", "name", "features", "segmenter", "input", "budget", "source", "note",
                    "features_ko", "segmenter_ko", "input_ko", "budget_ko", "source_ko", "note_ko"])
        w.writerows([list(r) + ko_columns(r) for r in ROWS])
    write_markdown(ROWS)
    print(len(ROWS), "methods ->", out, "and report/METHOD_NAMES.md")


if __name__ == "__main__":
    main()
