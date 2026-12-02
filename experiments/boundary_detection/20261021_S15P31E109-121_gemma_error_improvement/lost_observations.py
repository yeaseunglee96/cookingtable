from cache_scores import HERE,core

def main():
    out=HERE/'runs/lost_audit_v1';cases=core.read(out/'cases.json')
    notes=[
        '22.5초에 손과 잘린 채소가 접근하고 23~24.5초 계란 위에 채소가 들어간다. 새 점수는 기준을 넘지만 먼저 고른21초와의3초 간격 때문에 가까운 후보가 탈락했다.',
        '49~50초 흰 용기·도구 취급,51초 전후 팬 내용물 취급이 보인다. 새 점수는 기준을 넘으나54초 후보와 간격 경쟁으로52초 부근을 버렸다. 재료 정체는 작은 프레임에서 확정하지 않는다.',
        '4.5~6.5초 손이 팬 위에서 계란을 깨거나 넣는 동작이 보인다. 경계 부근 새 점수가0.75 이상인데도 고득점 구간의 양끝4·8초만 남겨 내부5~6초를 버렸다.',
        '136.5초 김이 있고138~139초 숟가락·작은 용기 취급이 보인다. 새 모델 자체의 점수가 낮아 기준을 통과하지 못했다. 조미료 정체와 낮은 점수의 신경망 내부 원인은 확정할 수 없다.',
        '41초 양파 투입,41.5초 손이 물러난 뒤42초 조용한 팬이다. 새42초 예측이41초 투입/42초 조리 두 정답 중 하나에만 배정된다. 이 경우 특정 정답의 누락 여부는 동률 최대 매칭에 따라 바뀔 수 있다.',
        '246~250초 손·도구가 팬 위를 움직인다.248초 자체의 새 점수는 기준 이상이나250초 등 인접 후보의3초 간격 억제로 탈락했다. 참깨 알갱이 여부는 작은 프레임에서 확정하지 않는다.',
        '183초에 쌀이 이미 놓여 있고184~187초 도구가 그 위에 놓이거나 움직인다. 새 모델은182초 투입 단서를 앞서 골랐고185초 사람 단계 시작 부근 점수는 낮다.',
        '259~263초 팬 내용물은 거의 놓여 있고 명확한 새 손·용기 투입은 보이지 않는다. 마무리 오일의 존재는 이 샘플만으로 확정하기 어렵다. 새 점수는 기준 미만이다.',
        '168~169초 도구로 밥을 모으고169.5초 이후 흰 그릇이 들어와170.5초 무렵 담는다. 사람 서빙 시작168.5초보다 명확한 용기 단서가 늦다. 새 점수는 시작 시점에 낮고171초 예측을 남겼다.'
    ]
    assert len(cases)==len(notes)==9
    core.dump(out/'visual_observations.json',dict(at=core.now(),contexts=9,frames=63,pages_viewed=[1,2],review='Agent original-frame contact sheet inspection, not human reannotation or full playback',
        observations=[dict(case_id=c['case_id'],observation=n,image=c['image'],image_sha256=c['image_sha256']) for c,n in zip(cases,notes)],labels_modified=False))
    lines=['# 기존 TP가 새 FN으로 바뀐 9개 경계','',
        '원래29개중20개가 유지되고9개가 누락됐다. 새로3개를 찾아 총23개가 됐다. 그중 L05는 인접 정답의 최대 일대일 할당 모호성이 있어 특정 정답의 누락은 교환될 수 있다. 합계는 불변이다.','',
        '수치상 탈락 경로: 낮은 boundary 점수4개, spacing3 억제3개, episode 내부 삭제1개, 할당 경쟁1개. pair 점수를 섞어서만 임계값 아래로 내려간 경우는0개다. 반복 억제 학습이 원인이라는 인과 주장은 이 관찰만으로 확정하지 않는다.','']
    for c,n in zip(cases,notes):lines += [f"## {c['case_id']} {c['video_id']} · {c['time_s']:.3f}초",'',n,'',f"기존예측 {c['old_prediction_s']}초 / 새근접 {c['nearest_new_predictions'][:2]} / 새결합 점수 최대 {c['combined_max_within1s']:.4f} / {c['reason']}",'',f"라벨 `{c['reference_path']}`, 검수 `{c['review_path']}`, OID `{c['oid']}`.",'',f"![{c['case_id']}]({c['image'].replace(chr(92),'/')})",'']
    (out/'report.md').write_text('\n'.join(lines),encoding='utf-8')

if __name__=='__main__':main()
