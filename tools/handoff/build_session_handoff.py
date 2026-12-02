
# Resolve shared imports after the workspace folder migration.
import sys as _workspace_sys
from pathlib import Path as _WorkspacePath
_WORKSPACE_ROOT = next(p for p in _WorkspacePath(__file__).resolve().parents if (p / 'AGENTS.md').is_file())
for _directory in ["experiments/archive/legacy/scripts","tools/dataset","tools/reports","tools/handoff","tests/legacy","tools/database","presentations/tools","methods/baseline"]:
    _workspace_sys.path.insert(0, str(_WORKSPACE_ROOT / _directory))

from path_support import rebase
"""Render the local resumption record with verified measurements and file links."""

import hashlib
import html
import json
from pathlib import Path
from urllib.parse import quote

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'AGENTS.md').is_file())


def read(path):
    return rebase(json.loads(path.read_text(encoding="utf-8")))


def main():
    state = read(ROOT / "NEXT_SESSION.json")
    sources = [
        "experiments/preprocessing/gpu_resident_diff/summary.json",
        "experiments/frame_sampling/feature_statistics/summary.json",
        "experiments/frame_sampling/feature_statistics/review/statistics_review_results.json",
        "experiments/review_loop/bulgogi_tracked/comparison.json",
    ]
    gpu, features, review, bulgogi = [read(ROOT / path) for path in sources]
    esc = html.escape
    parts = [f"<h1>{esc(state['title'])}</h1>",
             f"<p class='muted'>{esc(state['date_kst'])} KST · {esc(state['session_status'])}</p>",
             f"<p><strong>{esc(state['objective'])}</strong></p>",
             f"<p>{esc(state['background_workers'])}</p>",
             "<nav><a href='#latest'>마지막 논점</a><a href='#measurements'>실측</a><a href='#resume'>재개 순서</a><a href='#commands'>검증 명령</a><a href='#artifacts'>자료</a></nav>"]

    def section(key, title, anchor, ordered=False):
        tag = "ol" if ordered else "ul"
        content = "".join(f"<li>{esc(item)}</li>" for item in state[key])
        parts.append(f"<section id='{anchor}'><h2>{title}</h2><{tag}>{content}</{tag}></section>")

    section("latest_discussion", "마지막 논점과 다음 피처 비교", "latest")
    section("resume_order", "다음 작업의 순서", "resume", ordered=True)
    parts.append("<section id='measurements'><h2>확인한 수치와 해석 범위</h2><h3>GPU 유지 차분과 평균</h3><div class='scroll'><table><tr><th>경로</th><th>전체영상 처리 중앙값</th></tr>")
    gpu_names = {"cpu_full": "CPU 해독과 차분 평균", "nvdec_cpu_diff": "NVDEC 해독 후 CPU 차분 평균", "nvdec_gpu_diff": "NVDEC부터 GPU 차분 평균까지 유지"}
    for row in gpu["aggregate"]:
        parts.append(f"<tr><td>{gpu_names[row['mode']]}</td><td>{row['median_elapsed_s']:.2f}초</td></tr>")
    parts.append("</table></div><p>10개 영상 32.25분, 2fps3,870장. 3회 반복 중앙값. 동일 NVDEC 경로에서 GPU 유지의 추가 시간 감소는 약6.5%. nativeY 픽셀 선택 조건이며 최종 의미 라벨 품질 실험이 아니다. 일회 초기화·imports 제외, 오프라인 배치32와 반복 파일 캐시 조건.</p><h3>피처 통계와 판독 계획</h3><div class='scroll'><table><tr><th>3개 분 설정</th><th>후보</th><th>계획 프레임</th><th>2fps 대비 감소</th></tr>")
    names = {"gray_diff": "회색 차분", "hsv_hist": "전체 HS", "center_roi_hist": "중앙 ROI HS",
             "gray_roi_meanrank": "차분과 ROI 평균순위", "full_roi_meanrank": "전체와 ROI 평균순위",
             "all_meanrank": "3신호 평균순위", "vote2_q95": "상위5% 2개 이상", "vote3_q95": "상위5% 모두", "uniform": "균일 후보 기준선"}
    for row in features["aggregate"]:
        if row["density_pm"] == 3:
            parts.append(f"<tr><td>{names[row['method']]}</td><td>{row['candidate_count']}/{row['requested_k']}</td><td>{row['planned_frames']:,}</td><td>{row['reduction_vs_2fps_pct']:.1f}%</td></tr>")
    corr = next(p["macro_mean"] for p in features["correlation_pairs"] if p["features"] == ["hsv_hist", "center_roi_hist"])
    parts.append(f"</table></div><p>전체HS와중앙ROI HS의클립별Spearman평균 {corr:.3f}. 정답 확률이 아니다. AND는 K미달로 판독량이 줄고, 무제한 OR계획 합집합은3개/분에서 {review['or_single_frame_union_counts']['3']:,}장으로 늘어난다. 중요전이 확률·비선택 누락위험은미검증이다.</p>")
    parts.append("<img src='experiments/frame_sampling/feature_statistics/frame_budget.png' alt='같은 후보 K와 투표 정책의 판독 예정 프레임'><h3>기존 불고기 모델 판독</h3><div class='scroll'><table><tr><th>방식</th><th>프레임</th><th>모델 호출</th><th>total tokens</th></tr>")
    for method, label in [("baseline", "기본1fps"), ("adaptive", "적응형")]:
        row = bulgogi["methods"][method]
        parts.append(f"<tr><td>{label}</td><td>{row['frame_count']}</td><td>{row['calls']}</td><td>{row['usage']['total_tokens']:,}</td></tr>")
    parts.append("</table></div><p>단일 개발 영상·방식별1회·Codex 시각 참조7큰단계. 독립 사람GT가 아니며 특정 피처만 바꾼 실험도 아니다. 과거 기록이고 현재 새 호출을 한 것은 아니다.</p></section>")
    section("scope", "회사 과제와 범위", "scope")
    section("implementation_state", "구현된 것과 미검증 부분", "implementation")
    section("company_questions", "회사와 확인할 질문", "questions")
    parts.append("<section id='commands'><h2>검증 명령</h2><p>아래는 검증 명령이다. 모델 추론·전체영상 벤치마크 재실행 명령이 아니다. 실행하면 일부 검사 JSON과 스크린샷이 갱신된다. cwd는프로젝트루트기준이다.</p>")
    for command in state["commands"]:
        parts.append(f"<h3>{esc(command['title'])}</h3><p>작업 폴더: <code>{esc(command['cwd'])}</code></p><pre>{esc(command['command'])}</pre><p>{esc(command['effect'])}</p>")
    parts.append("</section><section id='artifacts'><h2>바로 열 자료</h2><ul>")
    for artifact in state["artifacts"]:
        assert (ROOT / artifact["path"]).is_file(), artifact["path"]
        parts.append(f"<li><a href='{quote(artifact['path'], safe='/')}'>{esc(artifact['title'])}</a> <small>{esc(artifact['path'])}</small></li>")
    parts.append("</ul><p>다음 작업의 구조화된 기록: <a href='NEXT_SESSION.json'>NEXT_SESSION.json</a>. 보고서를 다시 만들려면 <code>python tools/handoff/build_session_handoff.py</code>.</p></section>")
    section("warnings", "혼동하지 말아야 할 것", "warnings")
    head = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(state['title'])}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#fff;color:#242b2f;font:16px/1.75 system-ui,sans-serif;letter-spacing:0}}main{{max-width:1120px;margin:auto;padding:28px}}h1{{font-size:27px;line-height:1.4}}h2{{font-size:22px;margin:26px 0 12px}}h3{{font-size:18px}}section{{border-bottom:1px solid #d9e1e4;padding-bottom:24px}}a{{color:#096d56}}nav{{display:flex;flex-wrap:wrap;gap:16px}}li{{margin:10px 0}}small,.muted{{color:#5b656c}}small{{display:block;overflow-wrap:anywhere}}pre{{background:#f1f4f5;padding:14px;white-space:pre-wrap;overflow-wrap:anywhere}}code{{font:14px Consolas,monospace}}img{{display:block;max-width:100%;height:auto;margin:18px 0}}.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:11px;text-align:left;border-bottom:1px solid #d9e1e4}}th{{background:#edf3f1}}@media(max-width:650px){{main{{padding:16px}}h1{{font-size:23px}}table{{min-width:650px}}}}
</style></head><body><main>"""
    (ROOT / "NEXT_SESSION.html").write_text(head + "".join(parts) + "</main></body></html>", encoding="utf-8")
    snapshot = {"date_kst": state["date_kst"], "source_hashes": {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in sources},
                "linked_files_verified": len(state["artifacts"]), "no_new_model_calls": True}
    (ROOT / "NEXT_SESSION_sources.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Built {ROOT / 'NEXT_SESSION.html'}; {len(state['artifacts'])} artifact links verified")


if __name__ == "__main__":
    main()
