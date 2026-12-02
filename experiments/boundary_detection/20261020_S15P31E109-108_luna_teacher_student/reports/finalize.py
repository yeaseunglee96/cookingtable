"""Freeze validation-selected checkpoints, then summarize a single final test."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def freeze():
    target=BASE/"reports/final_selection_frozen.json";assert not target.exists(),"Frozen selection already exists"
    ledger=read(BASE/"student/model_selection.json")
    choices=[(ledger["baseline"],"best","baseline"),(ledger["selected_auxiliary"],"best","controlled160_auxiliary")]
    if ledger.get("selected_continuation"):choices.append((ledger["selected_continuation"],"best","continued_weights_best_separate_budget"))
    if ledger.get("latest_continuation"):choices.append((ledger["latest_continuation"],"last","latest_continued_weights_secondary"))
    selected=[]
    for name,kind,category in choices:
        run=BASE/"student/runs"/name;p=read(run/"pointers.json")[kind]
        assert sha(run/p["path"])==p["sha256"]
        assert not list(run.glob("eval_*_test/receipt.json")),"Final test already exists; freezing afterward is invalid"
        selected.append(dict(run=name,checkpoint_kind=kind,checkpoint=p,config=read(run/"config.json"),category=category))
    state=read(BASE/"state.json")
    obj=dict(created_utc=datetime.now(timezone.utc).isoformat(),jira="S15P31E109-108",selection_ledger_sha256=sha(BASE/"student/model_selection.json"),
             selection_policy=ledger["fixed_selection_rule"],test_consulted=False,selected=selected,
             cohort_sha256=sha(BASE/"cohort.json"),teacher_validated=sum(v["status"]=="teacher_validated" for v in state["jobs"].values()))
    target.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8");print(json.dumps(obj))
def report():
    assert datetime.now(timezone.utc)>=datetime.fromisoformat("2026-10-20T17:40:00+09:00")
    frozen=read(BASE/"reports/final_selection_frozen.json");lines=["# 2026-10-20 최종 S1·S2 벤치마크","",
       "17:40 이후 고정 test 6편을 평가했다. 모델 선택에는 사람 validation weighted BCE만 썼고, 선택 모델·체크포인트 hash는 평가 전에 고정했다. 이 영상들은 이전 개발에 노출됐던 자료이며 새 독립 일반화 검증으로 해석하지 않는다.","",
       "| 모델 | 학습 조건 | F1 ±1초 | F1 ±3초 | F1 ±5초 | A 포착 | 선택/전체 프레임 |","| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    evidence=[]
    labels={"baseline":"사람 정답 기준", "controlled160_auxiliary":"같은 초기화160step+Teacher", "continued_weights_best_separate_budget":"연속 학습 best(부모160상속)", "latest_continued_weights_secondary":"최신 연속 학습(보조 비교)"}
    for choice in frozen["selected"]:
        run=BASE/"student/runs"/choice["run"];folders=list(run.glob("eval_"+choice["checkpoint_kind"]+"*_test"));assert len(folders)==1,(choice["run"],folders)
        folder=folders[0];receipt=read(folder/"receipt.json");assert receipt["checkpoint_sha256"]==choice["checkpoint"]["sha256"]
        s={float(r["tolerance_s"]):r for r in read(folder/"summary.json") if r["split"]=="test"};assert set(s)=={1.,3.,5.}
        r=s[1.];assert r["videos"]==6
        lines.append(f"| {choice['run']} ({choice['checkpoint_kind']}, step{choice['checkpoint']['step']}) | {labels[choice['category']]} | {s[1.]['f1']:.4f} | {s[3.]['f1']:.4f} | {s[5.]['f1']:.4f} | {r['A_hits']}/{r['A_total']} | {r['selected_frames']}/{r['available_frames']} |")
        evidence.append(dict(run=choice["run"],evaluation=folder.relative_to(BASE).as_posix(),receipt=receipt,summary=list(s.values())))
    state=read(BASE/"state.json");counts={}
    for j in state["jobs"].values():counts[j["status"]]=counts.get(j["status"],0)+1
    lines += ["","F1은6편 합산 micro 수치다. 고정 threshold0.5/refractory2초의 경계 후보이며 S2는 기본10초+검출 후2초 burst다. 선택 프레임 수가 서로 달라 동일 예산 비교가 아니다. 이전 Task105의 전영상 top-k/그룹 OOF와 조건이 달라 직접 점수 순위를 매기지 않는다.","",
              "검증 기준으로 고른 모델은 teacher_aux_v2다. 연속 학습 best는 그 부모160step 가중치를 유지했다. 최신400step 결과는 평가 전에 정한 보조 비교이며 test 점수를 보고 모델을 다시 선택하지 않았다. 최신 모델의 F1은 높지만 A 포착 수는22/46에서17/46으로 줄고 선택 프레임도411에서286으로 줄었다. S1 경계 정확도와 S2 관측 기회를 함께 판단해야 한다.","",
              "Teacher는 실제720p·1fps 이미지를 판독했다. Luna를 요청했지만 실제 모델 신원은 미노출(null/unknown)이며, AI 보조 신호는 reviewed:false로 보존한다. Student는 기존224×224 MobileNet 처리의 특징 캐시를 사용하며 새로운720p 인코더 추론과 전체 영상 지연을 측정하지 않았다.","",
              "Teacher 큐 종료 상태: `"+json.dumps(counts)+"`. 남은 창은 새 세션에서 이어 처리한다. 사람 검수 상태를 변경하지 않았다.","",
              "모델·optimizer·scheduler·RNG·cursor·준비 데이터·해시와 재개 절차를 보존했다. [집 재개 안내](HOME_RESUME.md), [파이프라인 이미지와 상세 설명](../visualization/README.md), [평가 전 선택 고정](final_selection_frozen.json)을 참조한다."]
    (BASE/"reports/final_benchmark.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    out=dict(created_utc=datetime.now(timezone.utc).isoformat(),selection_sha256=sha(BASE/"reports/final_selection_frozen.json"),evidence=evidence,queue_counts=counts)
    (BASE/"reports/final_benchmark.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8");print(json.dumps(dict(status="reported",models=len(evidence),queue_counts=counts)))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("command",choices=["freeze","report"]);a=p.parse_args();globals()[a.command]()
